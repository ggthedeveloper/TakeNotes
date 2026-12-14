import { useState } from 'react';
import {
  ArrowLeft,
  CheckCircle2,
  Edit3,
  Eye,
  FileDown,
  History,
  PenTool,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
} from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { HandwrittenStudioPanel } from '@/features/handwriting/HandwrittenStudioPanel';
import { NotesEditor } from '@/features/notes/NotesEditor';
import { NotesViewer } from '@/features/notes/NotesViewer';
import {
  useNotesCoverageQuery,
  useNotesDocumentQuery,
  useNotesVersionsQuery,
  useRegenerateNotesMutation,
  useRestoreNotesVersionMutation,
  useUpdateNotesMutation,
} from '@/hooks/useNotes';
import { ApiClientError } from '@/services/apiClient';
import type { NotesGenerationMode, NotesUpdatePayload } from '@/types/api';
import { formatDate } from '@/utils/formatters';

export function NotesStudioPage() {
  const { documentId = '' } = useParams<{ documentId: string }>();
  const docQuery = useNotesDocumentQuery(documentId);
  const versionsQuery = useNotesVersionsQuery(documentId, docQuery.isSuccess);
  const coverageQuery = useNotesCoverageQuery(documentId, docQuery.isSuccess);
  const updateMutation = useUpdateNotesMutation(documentId);
  const regenerateMutation = useRegenerateNotesMutation(documentId);
  const restoreMutation = useRestoreNotesVersionMutation(documentId);

  const [tab, setTab] = useState<'view' | 'edit' | 'handwritten'>('view');
  const [showVersions, setShowVersions] = useState(false);
  const [showCoverage, setShowCoverage] = useState(false);
  const [conflictError, setConflictError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [regenMode, setRegenMode] = useState<NotesGenerationMode>('detailed');
  const [regenLanguage, setRegenLanguage] = useState<'en' | 'hi' | 'hinglish'>('en');

  const doc = docQuery.data;
  const versions = versionsQuery.data ?? [];
  const coverage = coverageQuery.data ?? doc?.coverage_report;

  const handleSave = async (payload: NotesUpdatePayload) => {
    setConflictError(null);
    setActionError(null);
    try {
      await updateMutation.mutateAsync(payload);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409) {
        setConflictError(err.message);
      } else if (err instanceof ApiClientError) {
        setActionError(err.message);
      } else {
        setActionError('Failed to save notes document.');
      }
    }
  };

  const handleRegenerate = async () => {
    setActionError(null);
    try {
      await regenerateMutation.mutateAsync({
        generation_mode: regenMode,
        language: regenLanguage,
      });
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Failed to regenerate notes.');
    }
  };

  const handleRestore = async (versionNumber: number) => {
    setActionError(null);
    setConflictError(null);
    try {
      await restoreMutation.mutateAsync(versionNumber);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : 'Failed to restore version.');
    }
  };

  if (docQuery.isLoading) {
    return (
      <AppShell>
        <Spinner label="Loading Notes Studio..." />
      </AppShell>
    );
  }

  if (docQuery.isError || !doc) {
    const errStatus = docQuery.error instanceof ApiClientError ? docQuery.error.status : null;
    const errTitle =
      errStatus === 403
        ? 'Access Denied'
        : errStatus === 404
          ? 'Notes Document Not Found'
          : 'Unable to load notes document';
    return (
      <AppShell>
        <div className="mx-auto max-w-3xl space-y-4">
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-indigo-600 dark:text-slate-300"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to Dashboard
          </Link>
          <Alert variant="error" title={errTitle}>
            {docQuery.error instanceof ApiClientError
              ? docQuery.error.message
              : 'The requested notes document could not be found.'}
          </Alert>
        </div>
      </AppShell>
    );
  }

  const backHref = doc.source_id ? `/sources/${doc.source_id}` : '/dashboard';

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <Link
              to={backHref}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Workspace
            </Link>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-bold text-slate-900 dark:text-slate-50 sm:text-2xl">
                {doc.title}
              </h1>
              <Badge variant="indigo">{doc.generation_mode}</Badge>
              <Badge variant="neutral">{doc.language}</Badge>
              <Badge variant={doc.status === 'completed' ? 'emerald' : 'amber'}>
                {doc.status} &bull; v{doc.version}
              </Badge>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant={tab === 'view' ? 'primary' : 'secondary'}
              leftIcon={<Eye className="h-3.5 w-3.5" />}
              onClick={() => setTab('view')}
            >
              Read Mode
            </Button>
            <Button
              size="sm"
              variant={tab === 'edit' ? 'primary' : 'secondary'}
              leftIcon={<Edit3 className="h-3.5 w-3.5" />}
              onClick={() => setTab('edit')}
            >
              Edit Notes
            </Button>
            <Button
              size="sm"
              variant={tab === 'handwritten' ? 'primary' : 'secondary'}
              leftIcon={<PenTool className="h-3.5 w-3.5" />}
              onClick={() => setTab('handwritten')}
            >
              Handwritten View
            </Button>
            <Link
              to={`/studio?documentId=${doc.id}`}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-900 dark:bg-indigo-950/60 dark:text-indigo-300"
            >
              <FileDown className="h-3.5 w-3.5" />
              Export in Studio
            </Link>
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<ShieldCheck className="h-3.5 w-3.5" />}
              onClick={() => setShowCoverage((v) => !v)}
            >
              Coverage ({coverage ? `${Math.round(coverage.coverage_score * 100)}%` : '—'})
            </Button>
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<History className="h-3.5 w-3.5" />}
              onClick={() => setShowVersions((v) => !v)}
            >
              Versions ({versions.length})
            </Button>
          </div>
        </div>

        {actionError && (
          <Alert variant="error" title="Action Error">
            {actionError}
          </Alert>
        )}

        {/* Regeneration Bar */}
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3.5">
            <div className="flex flex-wrap items-center gap-2">
              <label
                htmlFor="studio-regen-mode"
                className="text-xs font-medium text-slate-600 dark:text-slate-300"
              >
                Regenerate as:
              </label>
              <select
                id="studio-regen-mode"
                value={regenMode}
                onChange={(e) => setRegenMode(e.target.value as NotesGenerationMode)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                <option value="professor">Professor Mode</option>
                <option value="detailed">Detailed Mode</option>
                <option value="beginner">Beginner Mode</option>
                <option value="exam">Exam Mode</option>
                <option value="revision">Revision Mode</option>
              </select>
              <select
                aria-label="Regenerate language"
                value={regenLanguage}
                onChange={(e) => setRegenLanguage(e.target.value as 'en' | 'hi' | 'hinglish')}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish</option>
              </select>
            </div>
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              isLoading={regenerateMutation.isPending}
              onClick={handleRegenerate}
            >
              Regenerate New Version
            </Button>
          </CardContent>
        </Card>

        {/* Coverage Drawer */}
        {showCoverage && coverage && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Phase 3 Coverage &amp; Verification Report
              </CardTitle>
              <CardDescription>
                Deterministic comparison between generated notes and Phase 3 extracted knowledge.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900">
                  <div className="text-xs text-slate-500">Overall Coverage</div>
                  <div className="text-lg font-bold text-emerald-700 dark:text-emerald-400">
                    {Math.round(coverage.coverage_score * 100)}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900">
                  <div className="text-xs text-slate-500">Concepts</div>
                  <div className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    {coverage.covered_concepts}/{coverage.total_concepts}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900">
                  <div className="text-xs text-slate-500">Definitions</div>
                  <div className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    {coverage.covered_definitions}/{coverage.total_definitions}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900">
                  <div className="text-xs text-slate-500">Examples</div>
                  <div className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    {coverage.covered_examples}/{coverage.total_examples}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 p-3 dark:bg-slate-900">
                  <div className="text-xs text-slate-500">Equations</div>
                  <div className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    {coverage.covered_equations}/{coverage.total_equations}
                  </div>
                </div>
              </div>
              {coverage.warnings.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-xs text-amber-700 dark:text-amber-300">
                  {coverage.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        )}

        {/* Version History Drawer */}
        {showVersions && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Version History</CardTitle>
              <CardDescription>
                Every generated draft and manual/autosaved edit is stored as an immutable snapshot.
              </CardDescription>
            </CardHeader>
            <CardContent className="divide-y divide-slate-200 dark:divide-slate-800">
              {versions.map((ver) => (
                <div
                  key={ver.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2.5 first:pt-0 last:pb-0"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge variant={ver.version_number === doc.version ? 'emerald' : 'neutral'}>
                        v{ver.version_number}
                      </Badge>
                      <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                        {ver.change_summary}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">{formatDate(ver.created_at)}</p>
                  </div>
                  {ver.version_number !== doc.version && (
                    <Button
                      size="sm"
                      variant="secondary"
                      leftIcon={<RotateCcw className="h-3.5 w-3.5" />}
                      isLoading={restoreMutation.isPending}
                      onClick={() => void handleRestore(ver.version_number)}
                    >
                      Restore v{ver.version_number}
                    </Button>
                  )}
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* Main Content */}
        {doc.status !== 'completed' && !doc.document_content && (
          <Card>
            <CardContent className="py-10 text-center">
              <Spinner label={`Notes status: ${doc.status}...`} />
            </CardContent>
          </Card>
        )}

        {doc.document_content && tab === 'view' && <NotesViewer doc={doc.document_content} />}

        {doc.document_content && tab === 'edit' && (
          <NotesEditor
            doc={doc}
            onSave={handleSave}
            isSaving={updateMutation.isPending}
            conflictError={conflictError}
            onReloadLatest={() => {
              setConflictError(null);
              void docQuery.refetch();
            }}
          />
        )}

        {doc.document_content && tab === 'handwritten' && (
          <HandwrittenStudioPanel documentId={doc.id} />
        )}
      </div>
    </AppShell>
  );
}
