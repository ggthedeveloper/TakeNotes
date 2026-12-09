import { useEffect, useState } from 'react';
import { BrainCircuit, History, RefreshCw, Sparkles } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { StructuredAnalysisViewer } from '@/features/analysis/StructuredAnalysisViewer';
import {
  useLectureAnalysisHistoryQuery,
  useLectureAnalysisQuery,
  useRetryLectureAnalysisMutation,
  useStartLectureAnalysisMutation,
} from '@/hooks/useAnalysis';
import { useProvidersQuery } from '@/hooks/useSystem';
import { ApiClientError } from '@/services/apiClient';
import type { Lecture } from '@/types/api';
import { formatDate } from '@/utils/formatters';

export function LectureAnalysisDashboard({
  lecture,
  sourceId,
  onNavigateToSegment,
}: {
  lecture: Lecture;
  sourceId: string;
  onNavigateToSegment: (segmentIds: string[], startTime: number) => void;
}) {
  const providersQuery = useProvidersQuery();
  const analysisQuery = useLectureAnalysisQuery(lecture.id);
  const historyQuery = useLectureAnalysisHistoryQuery(lecture.id);
  const startMutation = useStartLectureAnalysisMutation(sourceId);
  const retryMutation = useRetryLectureAnalysisMutation(sourceId);

  const llmProviders = (providersQuery.data?.providers ?? []).filter((p) =>
    p.capabilities.includes('llm'),
  );

  const [provider, setProvider] = useState('mock');
  const [model, setModel] = useState('mock-lecture-v1');
  const [outputLanguage, setOutputLanguage] = useState<'en' | 'hi' | 'hinglish'>('en');
  const [analysisDepth, setAnalysisDepth] = useState<'concise' | 'standard' | 'deep'>('standard');
  const [maxChunkTokens, setMaxChunkTokens] = useState(1800);
  const [overlapTokens, setOverlapTokens] = useState(200);
  const [selectedHistoryId, setSelectedHistoryId] = useState<string | null>(null);

  useEffect(() => {
    if (providersQuery.data) {
      setProvider(providersQuery.data.default_provider);
      setModel(providersQuery.data.default_model);
    }
  }, [providersQuery.data]);

  const activeProviderObj = llmProviders.find((p) => p.name === provider);

  const handleProviderChange = (nextProvider: string) => {
    setProvider(nextProvider);
    const found = llmProviders.find((p) => p.name === nextProvider);
    if (found) {
      setModel(found.default_model);
    }
  };

  const handleStart = async () => {
    setSelectedHistoryId(null);
    await startMutation.mutateAsync({
      lectureId: lecture.id,
      payload: {
        provider,
        model,
        output_language: outputLanguage,
        analysis_depth: analysisDepth,
        max_chunk_tokens: maxChunkTokens,
        overlap_tokens: overlapTokens,
      },
    });
  };

  const latest = analysisQuery.data;
  const historyItems = historyQuery.data?.items ?? [];
  const displayedAnalysis =
    (selectedHistoryId ? historyItems.find((h) => h.id === selectedHistoryId) : null) || latest;

  const isNotFound =
    analysisQuery.error instanceof ApiClientError && analysisQuery.error.status === 404;

  const mutationError =
    startMutation.error instanceof ApiClientError
      ? startMutation.error.message
      : retryMutation.error instanceof ApiClientError
        ? retryMutation.error.message
        : null;

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <BrainCircuit className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                <CardTitle>Lecture Understanding Engine — {lecture.title}</CardTitle>
                <Badge variant={lecture.has_transcript ? 'emerald' : 'amber'}>
                  {lecture.has_transcript ? 'Transcript Ready' : 'Transcript Required'}
                </Badge>
                {latest && (
                  <Badge
                    variant={
                      latest.status === 'completed'
                        ? 'emerald'
                        : latest.status === 'failed'
                          ? 'amber'
                          : 'indigo'
                    }
                  >
                    v{latest.analysis_version} &bull; {latest.status}
                  </Badge>
                )}
              </div>
              <CardDescription className="mt-1">
                Multi-pass educational analysis preserving teaching sequence, concepts, examples,
                equations, and transcript timestamps.
              </CardDescription>
            </div>

            <div className="flex shrink-0 flex-wrap gap-2">
              {latest?.status === 'failed' && (
                <Button
                  size="sm"
                  variant="secondary"
                  leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                  isLoading={retryMutation.isPending}
                  onClick={() => retryMutation.mutate(lecture.id)}
                >
                  Retry Analysis
                </Button>
              )}
              <Button
                size="sm"
                leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                disabled={!lecture.has_transcript}
                isLoading={startMutation.isPending}
                onClick={handleStart}
              >
                {latest ? 'Run New Analysis Version' : 'Analyze Lecture'}
              </Button>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {!lecture.has_transcript && (
            <Alert variant="warning">
              Upload an SRT/VTT subtitle file or complete audio transcription for this lecture
              before running Lecture Understanding.
            </Alert>
          )}

          {mutationError && <Alert variant="error">{mutationError}</Alert>}

          {/* Configurability Controls */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div className="space-y-1">
              <label
                htmlFor="analysis-provider"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                AI Provider
              </label>
              <select
                id="analysis-provider"
                value={provider}
                onChange={(e) => handleProviderChange(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {llmProviders.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.display_name} {p.is_configured ? '' : '(Key Missing)'}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label
                htmlFor="analysis-model"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Model
              </label>
              <select
                id="analysis-model"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {(activeProviderObj?.supported_models ?? [model]).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label
                htmlFor="analysis-language"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Output Language
              </label>
              <select
                id="analysis-language"
                value={outputLanguage}
                onChange={(e) => setOutputLanguage(e.target.value as 'en' | 'hi' | 'hinglish')}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                <option value="en">English</option>
                <option value="hi">Hindi (with English tech terms)</option>
                <option value="hinglish">Hinglish</option>
              </select>
            </div>

            <div className="space-y-1">
              <label
                htmlFor="analysis-depth"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Analysis Depth
              </label>
              <select
                id="analysis-depth"
                value={analysisDepth}
                onChange={(e) =>
                  setAnalysisDepth(e.target.value as 'concise' | 'standard' | 'deep')
                }
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                <option value="concise">Concise</option>
                <option value="standard">Standard</option>
                <option value="deep">Deep</option>
              </select>
            </div>

            <div className="space-y-1">
              <label
                htmlFor="analysis-chunk-tokens"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Max Chunk Tokens
              </label>
              <input
                id="analysis-chunk-tokens"
                type="number"
                min={200}
                max={16000}
                value={maxChunkTokens}
                onChange={(e) => setMaxChunkTokens(Number(e.target.value) || 1800)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>

            <div className="space-y-1">
              <label
                htmlFor="analysis-overlap-tokens"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300"
              >
                Context Overlap Tokens
              </label>
              <input
                id="analysis-overlap-tokens"
                type="number"
                min={0}
                max={2000}
                value={overlapTokens}
                onChange={(e) => setOverlapTokens(Number(e.target.value) || 0)}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>
          </div>

          {analysisQuery.isLoading && <Spinner label="Loading analysis status..." />}

          {!analysisQuery.isLoading && isNotFound && lecture.has_transcript && (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No analysis has been generated for this lecture yet. Click &ldquo;Analyze
              Lecture&rdquo; to start multi-pass processing.
            </p>
          )}

          {displayedAnalysis?.status === 'failed' && (
            <Alert variant="error" title="Analysis Failed">
              {displayedAnalysis.error_message || 'Lecture understanding failed.'}
            </Alert>
          )}

          {displayedAnalysis && displayedAnalysis.token_usage && (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-300">
              <span>
                Provider: <strong className="font-mono">{displayedAnalysis.provider}</strong> (
                <span className="font-mono">{displayedAnalysis.model}</span>)
              </span>
              {displayedAnalysis.token_usage.estimated_input_tokens !== undefined && (
                <span>
                  Est. Input: {displayedAnalysis.token_usage.estimated_input_tokens} tokens
                </span>
              )}
              {displayedAnalysis.token_usage.total_tokens !== undefined && (
                <span>Reported Total: {displayedAnalysis.token_usage.total_tokens} tokens</span>
              )}
            </div>
          )}

          {historyItems.length > 1 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 font-medium text-slate-600 dark:text-slate-400">
                <History className="h-3.5 w-3.5" />
                Versions:
              </span>
              {historyItems.map((h) => (
                <button
                  key={h.id}
                  type="button"
                  onClick={() => setSelectedHistoryId(h.id)}
                  className={`rounded-md border px-2 py-1 font-mono ${
                    displayedAnalysis?.id === h.id
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300'
                      : 'border-slate-200 text-slate-600 dark:border-slate-700 dark:text-slate-300'
                  }`}
                >
                  v{h.analysis_version} ({h.status}) &bull; {formatDate(h.created_at)}
                </button>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {displayedAnalysis?.status === 'completed' && displayedAnalysis.structured_output && (
        <StructuredAnalysisViewer
          understanding={displayedAnalysis.structured_output}
          onNavigateToSegment={onNavigateToSegment}
        />
      )}
    </div>
  );
}
