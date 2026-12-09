import { useEffect, useState } from 'react';
import { BookOpen, ExternalLink, Layers, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import {
  useGenerateLectureNotesMutation,
  useGeneratePlaylistNotesMutation,
  useLectureNotesQuery,
  useNotesJobQuery,
  useSourceNotesQuery,
} from '@/hooks/useNotes';
import { useProvidersQuery } from '@/hooks/useSystem';
import { ApiClientError } from '@/services/apiClient';
import type { CustomGenerationOptions, Lecture, NotesGenerationMode } from '@/types/api';
import { formatDate } from '@/utils/formatters';

const MODE_OPTIONS: Array<{ value: NotesGenerationMode; label: string; desc: string }> = [
  {
    value: 'professor',
    label: 'Professor Mode',
    desc: 'Preserves exact lecture sequence, observations, and worked derivations.',
  },
  {
    value: 'detailed',
    label: 'Detailed Mode',
    desc: 'Comprehensive explanations, comparisons, equations, and diagrams.',
  },
  {
    value: 'beginner',
    label: 'Beginner Mode',
    desc: 'Accessible explanations, terminology breakdowns, and simple analogies.',
  },
  {
    value: 'exam',
    label: 'Exam Mode',
    desc: 'High-yield definitions, formulas, solved problems, and pitfalls.',
  },
  {
    value: 'revision',
    label: 'Revision Mode',
    desc: 'Compact summaries, flashcards, and quick-review formulas.',
  },
  {
    value: 'custom',
    label: 'Custom Mode',
    desc: 'Customize tone, depth, focus topics, and block types.',
  },
];

const STATUS_BADGE: Record<
  string,
  { label: string; variant: 'neutral' | 'indigo' | 'violet' | 'emerald' | 'amber' }
> = {
  pending: { label: 'Queued', variant: 'neutral' },
  preparing_outline: { label: 'Preparing Outline', variant: 'indigo' },
  processing_topics: { label: 'Processing Topics', variant: 'indigo' },
  generating_explanations: { label: 'Generating Notes', variant: 'violet' },
  validating_coverage: { label: 'Validating Coverage', variant: 'violet' },
  assembling_notes: { label: 'Assembling', variant: 'indigo' },
  completed: { label: 'Ready', variant: 'emerald' },
  failed: { label: 'Failed', variant: 'amber' },
};

export function NotesGenerationPanel({
  sourceId,
  lectures,
  activeLecture,
}: {
  sourceId: string;
  lectures: Lecture[];
  activeLecture: Lecture | null;
}) {
  const providersQuery = useProvidersQuery();
  const [scope, setScope] = useState<'lecture' | 'playlist'>(
    activeLecture ? 'lecture' : lectures.length > 1 ? 'playlist' : 'lecture',
  );
  const [selectedLectureId, setSelectedLectureId] = useState<string>(
    activeLecture?.id ?? lectures[0]?.id ?? '',
  );
  const [mode, setMode] = useState<NotesGenerationMode>('detailed');
  const [language, setLanguage] = useState<'en' | 'hi' | 'hinglish'>('en');
  const [provider, setProvider] = useState('mock');
  const [model, setModel] = useState('mock-lecture-v1');
  const [customOptions, setCustomOptions] = useState<CustomGenerationOptions>({
    tone: 'academic',
    depth: 'comprehensive',
    include_analogies: false,
    include_derivations: true,
    include_examples: true,
    include_solved_problems: true,
    include_diagrams: true,
    include_flashcards: false,
    focus_topics: [],
    custom_instructions: '',
  });
  const [focusTopicsText, setFocusTopicsText] = useState('');
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (activeLecture) {
      setSelectedLectureId(activeLecture.id);
      setScope('lecture');
    }
  }, [activeLecture]);

  useEffect(() => {
    if (providersQuery.data) {
      setProvider(providersQuery.data.default_provider);
      setModel(providersQuery.data.default_model);
    }
  }, [providersQuery.data]);

  const llmProviders = (providersQuery.data?.providers ?? []).filter((p) =>
    p.capabilities.includes('llm'),
  );
  const activeProviderObj = llmProviders.find((p) => p.name === provider);

  const lectureNotesQuery = useLectureNotesQuery(
    scope === 'lecture' && selectedLectureId ? selectedLectureId : undefined,
  );
  const sourceNotesQuery = useSourceNotesQuery(sourceId);
  const jobQuery = useNotesJobQuery(activeJobId);

  const generateLecture = useGenerateLectureNotesMutation();
  const generatePlaylist = useGeneratePlaylistNotesMutation();

  const handleGenerate = async () => {
    setErrorMsg(null);
    const payload = {
      generation_mode: mode,
      language,
      provider,
      model,
      custom_options:
        mode === 'custom'
          ? {
              ...customOptions,
              focus_topics: focusTopicsText
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean),
            }
          : undefined,
    };
    try {
      const response =
        scope === 'playlist'
          ? await generatePlaylist.mutateAsync({ sourceId, payload })
          : await generateLecture.mutateAsync({
              lectureId: selectedLectureId,
              payload,
            });
      setActiveJobId(response.job.id);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg('Failed to start notes generation.');
      }
    }
  };

  const docs =
    scope === 'playlist'
      ? (sourceNotesQuery.data?.items ?? []).filter((d) => !d.lecture_id)
      : (lectureNotesQuery.data?.items ?? []);

  const isLoadingDocs =
    scope === 'playlist' ? sourceNotesQuery.isLoading : lectureNotesQuery.isLoading;

  const isGenerating = generateLecture.isPending || generatePlaylist.isPending;
  const activeJob = jobQuery.data;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2">
              <BookOpen className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
              Intelligent Notes Generation (Phase 4)
            </CardTitle>
            <CardDescription>
              Transform completed Phase 3 Lecture Understanding into structured, editable,
              coverage-verified educational notes.
            </CardDescription>
          </div>
          {lectures.length > 1 && (
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
              <button
                type="button"
                onClick={() => setScope('lecture')}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  scope === 'lecture'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'
                }`}
              >
                Single Lecture
              </button>
              <button
                type="button"
                onClick={() => setScope('playlist')}
                className={`inline-flex items-center gap-1 rounded-md px-3 py-1 text-xs font-medium transition ${
                  scope === 'playlist'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-300'
                }`}
              >
                <Layers className="h-3.5 w-3.5" />
                Combined Playlist
              </button>
            </div>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        {errorMsg && (
          <Alert variant="error" title="Generation Error">
            {errorMsg}
          </Alert>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {scope === 'lecture' && lectures.length > 0 && (
            <div>
              <label
                htmlFor="notes-lecture-select"
                className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Target Lecture
              </label>
              <select
                id="notes-lecture-select"
                value={selectedLectureId}
                onChange={(e) => setSelectedLectureId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {lectures.map((lec) => (
                  <option key={lec.id} value={lec.id}>
                    #{lec.playlist_position + 1} · {lec.title}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label
              htmlFor="notes-mode-select"
              className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Notes Mode
            </label>
            <select
              id="notes-mode-select"
              value={mode}
              onChange={(e) => setMode(e.target.value as NotesGenerationMode)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            >
              {MODE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="notes-language-select"
              className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              Output Language
            </label>
            <select
              id="notes-language-select"
              value={language}
              onChange={(e) => setLanguage(e.target.value as 'en' | 'hi' | 'hinglish')}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            >
              <option value="en">English (en)</option>
              <option value="hi">Hindi (hi)</option>
              <option value="hinglish">Hinglish (Technical Terms Preserved)</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="notes-provider-select"
              className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300"
            >
              AI Provider &amp; Model
            </label>
            <select
              id="notes-provider-select"
              value={provider}
              onChange={(e) => {
                const next = e.target.value;
                setProvider(next);
                const found = llmProviders.find((p) => p.name === next);
                if (found) setModel(found.default_model);
              }}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            >
              {llmProviders.length === 0 && <option value="mock">mock</option>}
              {llmProviders.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.name} ({p.default_model})
                </option>
              ))}
            </select>
            {activeProviderObj && activeProviderObj.supported_models.length > 1 && (
              <select
                aria-label="Model selection"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                {activeProviderObj.supported_models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        <p className="text-xs text-slate-500 dark:text-slate-400">
          {MODE_OPTIONS.find((m) => m.value === mode)?.desc}
        </p>

        {mode === 'custom' && (
          <div className="space-y-3 rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 dark:border-indigo-900/50 dark:bg-indigo-950/20">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
              Custom Generation Preferences
            </p>
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              {[
                { key: 'include_analogies', label: 'Include Analogies' },
                { key: 'include_derivations', label: 'Include Derivations' },
                { key: 'include_examples', label: 'Include Examples' },
                { key: 'include_solved_problems', label: 'Include Solved Problems' },
                { key: 'include_diagrams', label: 'Include Diagrams' },
                { key: 'include_flashcards', label: 'Include Flashcards' },
              ].map((toggle) => (
                <label
                  key={toggle.key}
                  className="flex items-center gap-2 text-xs text-slate-700 dark:text-slate-200"
                >
                  <input
                    type="checkbox"
                    checked={Boolean(customOptions[toggle.key as keyof CustomGenerationOptions])}
                    onChange={(e) =>
                      setCustomOptions((prev) => ({
                        ...prev,
                        [toggle.key]: e.target.checked,
                      }))
                    }
                  />
                  {toggle.label}
                </label>
              ))}
            </div>
            <div>
              <label
                htmlFor="custom-focus-topics"
                className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Focus Topics (comma-separated, optional)
              </label>
              <input
                id="custom-focus-topics"
                type="text"
                value={focusTopicsText}
                onChange={(e) => setFocusTopicsText(e.target.value)}
                placeholder="e.g. Gradient Descent, Backpropagation"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button
            leftIcon={<Sparkles className="h-4 w-4" />}
            isLoading={isGenerating}
            disabled={scope === 'lecture' && !selectedLectureId}
            onClick={handleGenerate}
          >
            {scope === 'playlist'
              ? 'Generate Combined Playlist Notes'
              : 'Generate Structured Notes'}
          </Button>

          {activeJob && (
            <div className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <Badge variant={STATUS_BADGE[activeJob.status]?.variant ?? 'neutral'}>
                {STATUS_BADGE[activeJob.status]?.label ?? activeJob.status}
              </Badge>
              <span>{activeJob.progress}%</span>
              {activeJob.error_message && (
                <span className="text-rose-600 dark:text-rose-400">{activeJob.error_message}</span>
              )}
            </div>
          )}
        </div>

        <div className="space-y-2 border-t border-slate-200 pt-4 dark:border-slate-800">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Generated Notes Documents
          </h4>
          {isLoadingDocs && <Spinner label="Loading generated notes..." />}
          {!isLoadingDocs && docs.length === 0 && (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              No notes generated for this selection yet. Run Phase 3 understanding first, then
              generate structured notes above.
            </p>
          )}
          {docs.length > 0 && (
            <div className="divide-y divide-slate-200 dark:divide-slate-800">
              {docs.map((doc) => {
                const badge = STATUS_BADGE[doc.status] ?? STATUS_BADGE.pending;
                const score = doc.coverage_report?.coverage_score;
                return (
                  <div
                    key={doc.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {doc.title}
                        </span>
                        <Badge variant={badge.variant}>{badge.label}</Badge>
                        <Badge variant="neutral">{doc.generation_mode}</Badge>
                        <Badge variant="neutral">{doc.language}</Badge>
                        <span className="text-xs text-slate-500">v{doc.version}</span>
                        {typeof score === 'number' && (
                          <span className="text-xs font-medium text-emerald-700 dark:text-emerald-400">
                            {Math.round(score * 100)}% coverage
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Updated {formatDate(doc.updated_at)}
                      </p>
                    </div>
                    <Link
                      to={`/notes/${doc.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
                    >
                      Open Notes Studio
                      <ExternalLink className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
