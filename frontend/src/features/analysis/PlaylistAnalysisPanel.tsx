import { GitBranch, Layers, ListVideo, Repeat, Sparkles } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { usePlaylistAnalysisQuery, useStartPlaylistAnalysisMutation } from '@/hooks/useAnalysis';
import { ApiClientError } from '@/services/apiClient';
import { formatTimestamp } from '@/utils/youtube';

export function PlaylistAnalysisPanel({
  sourceId,
  lectureCount,
}: {
  sourceId: string;
  lectureCount: number;
}) {
  const playlistQuery = usePlaylistAnalysisQuery(sourceId);
  const startPlaylistMutation = useStartPlaylistAnalysisMutation(sourceId);

  if (lectureCount < 2) {
    return null;
  }

  const isNotFound =
    playlistQuery.error instanceof ApiClientError && playlistQuery.error.status === 404;

  const startError =
    startPlaylistMutation.error instanceof ApiClientError
      ? startPlaylistMutation.error.message
      : null;

  const analysis = playlistQuery.data;
  const output = analysis?.structured_output;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <ListVideo className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <CardTitle>Playlist-Level Knowledge Synthesis</CardTitle>
              {analysis && (
                <Badge variant="indigo">
                  v{analysis.analysis_version} &bull; {analysis.status}
                </Badge>
              )}
            </div>
            <CardDescription>
              Combines analyzed lectures in original playlist sequence to map repeated concepts and
              cross-lecture relationships.
            </CardDescription>
          </div>
          <Button
            size="sm"
            leftIcon={<Sparkles className="h-3.5 w-3.5" />}
            isLoading={startPlaylistMutation.isPending}
            onClick={() => startPlaylistMutation.mutate({})}
          >
            Analyze Playlist
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {startError && <Alert variant="error">{startError}</Alert>}
        {playlistQuery.isLoading && <Spinner label="Loading playlist synthesis..." />}

        {!playlistQuery.isLoading && isNotFound && (
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Analyze one or more individual lectures first, then click &ldquo;Analyze Playlist&rdquo;
            to build the combined course topic sequence and cross-lecture links.
          </p>
        )}

        {output && (
          <div className="space-y-5">
            <p className="text-sm text-slate-700 dark:text-slate-300">{output.subject_overview}</p>

            {output.repeated_concepts.length > 0 && (
              <div>
                <h4 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  <Repeat className="h-4 w-4 text-violet-500" />
                  Repeated Concepts Across Lectures
                </h4>
                <div className="mt-2 flex flex-wrap gap-2">
                  {output.repeated_concepts.map((rc) => (
                    <Badge key={rc.concept_title} variant="violet">
                      {rc.concept_title} ({rc.occurrence_count} lectures)
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            {output.cross_lecture_relationships.length > 0 && (
              <div>
                <h4 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  <GitBranch className="h-4 w-4 text-indigo-500" />
                  Cross-Lecture Relationships
                </h4>
                <div className="mt-2 space-y-2">
                  {output.cross_lecture_relationships.map((rel, idx) => (
                    <div
                      key={idx}
                      className="rounded-lg border border-slate-200 p-3 text-xs dark:border-slate-800"
                    >
                      <div className="flex flex-wrap items-center gap-2 font-medium text-slate-900 dark:text-slate-100">
                        <Badge variant="indigo">{rel.relationship_type}</Badge>
                        <span>
                          {rel.from_lecture_title} &rarr; {rel.to_lecture_title}
                        </span>
                      </div>
                      <p className="mt-1 text-slate-600 dark:text-slate-400">{rel.evidence_note}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {output.combined_topic_sequence.length > 0 && (
              <div>
                <h4 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  <Layers className="h-4 w-4 text-sky-500" />
                  Combined Playlist Topic Sequence
                </h4>
                <div className="mt-2 divide-y divide-slate-200 rounded-lg border border-slate-200 dark:divide-slate-800 dark:border-slate-800">
                  {output.combined_topic_sequence.map((entry) => (
                    <div
                      key={entry.sequence_number}
                      className="flex flex-col justify-between gap-1 px-3 py-2 text-xs sm:flex-row sm:items-center"
                    >
                      <div>
                        <span className="font-mono text-slate-400">#{entry.sequence_number}</span>{' '}
                        <span className="font-semibold text-slate-900 dark:text-slate-100">
                          {entry.topic_title}
                        </span>{' '}
                        <span className="text-slate-500">({entry.lecture_title})</span>
                      </div>
                      <span className="font-mono text-slate-500">
                        {formatTimestamp(entry.start_time)}–{formatTimestamp(entry.end_time)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
