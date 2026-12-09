import { useEffect, useRef, useState } from 'react';
import { Download, FileText, Search } from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { useTranscriptQuery } from '@/hooks/useIngestion';
import { ApiClientError } from '@/services/apiClient';
import { ingestionService } from '@/services/ingestionService';
import { formatTimestamp } from '@/utils/youtube';

const SOURCE_METHOD_LABELS: Record<string, string> = {
  youtube_captions: 'YouTube Captions',
  subtitle_upload_srt: 'SRT Subtitle Upload',
  subtitle_upload_vtt: 'VTT Subtitle Upload',
  audio_transcription: 'Audio Transcription',
};

export function TranscriptViewer({
  lectureId,
  lectureTitle,
  highlightedSegmentIds = [],
}: {
  lectureId: string;
  lectureTitle: string;
  highlightedSegmentIds?: string[];
}) {
  const [viewMode, setViewMode] = useState<'segments' | 'full'>('segments');
  const [searchQuery, setSearchQuery] = useState('');
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const transcriptQuery = useTranscriptQuery(lectureId);
  const segmentRefs = useRef<Record<string, HTMLDivElement | null>>({});

  useEffect(() => {
    if (highlightedSegmentIds.length > 0) {
      setViewMode('segments');
      const firstId = highlightedSegmentIds[0];
      const el = segmentRefs.current[firstId];
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    }
  }, [highlightedSegmentIds]);

  const handleDownload = async (format: 'txt' | 'srt' | 'vtt') => {
    setDownloadError(null);
    try {
      await ingestionService.downloadTranscript(lectureId, format);
    } catch (err) {
      setDownloadError(
        err instanceof ApiClientError ? err.message : 'Could not download transcript.',
      );
    }
  };

  if (transcriptQuery.isLoading) {
    return (
      <Card>
        <CardContent className="py-10">
          <Spinner label="Loading transcript..." />
        </CardContent>
      </Card>
    );
  }

  if (transcriptQuery.error) {
    const msg =
      transcriptQuery.error instanceof ApiClientError
        ? transcriptQuery.error.message
        : 'Could not load transcript.';
    return <Alert variant="error">{msg}</Alert>;
  }

  const transcript = transcriptQuery.data;
  if (!transcript) return null;

  if (transcript.status !== 'completed') {
    return (
      <Alert variant="warning" title="Transcript Unavailable">
        {transcript.failure_reason ||
          'Automatic transcript acquisition was not available for this lecture. Upload an SRT/VTT subtitle file or authorized audio instead.'}
      </Alert>
    );
  }

  const filteredSegments = searchQuery.trim()
    ? transcript.segments.filter((seg) =>
        seg.text.toLowerCase().includes(searchQuery.trim().toLowerCase()),
      )
    : transcript.segments;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <FileText className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <CardTitle>{lectureTitle}</CardTitle>
              <Badge variant="indigo">{transcript.language.toUpperCase()}</Badge>
              <Badge variant="violet">
                {SOURCE_METHOD_LABELS[transcript.source_method] || transcript.source_method}
              </Badge>
            </div>
            <CardDescription>
              {transcript.segments.length} timestamped segment
              {transcript.segments.length === 1 ? '' : 's'} ready for Phase 3 study note synthesis.
            </CardDescription>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<Download className="h-3.5 w-3.5" />}
              onClick={() => handleDownload('txt')}
            >
              TXT
            </Button>
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<Download className="h-3.5 w-3.5" />}
              onClick={() => handleDownload('srt')}
            >
              SRT
            </Button>
            <Button
              size="sm"
              variant="secondary"
              leftIcon={<Download className="h-3.5 w-3.5" />}
              onClick={() => handleDownload('vtt')}
            >
              VTT
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {downloadError && <Alert variant="error">{downloadError}</Alert>}

        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
            <button
              type="button"
              onClick={() => setViewMode('segments')}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                viewMode === 'segments'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
              }`}
            >
              Timestamped Segments
            </button>
            <button
              type="button"
              onClick={() => setViewMode('full')}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                viewMode === 'full'
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
              }`}
            >
              Full Transcript
            </button>
          </div>

          {viewMode === 'segments' && (
            <div className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search transcript..."
                className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>
          )}
        </div>

        {viewMode === 'segments' ? (
          <div className="max-h-96 space-y-2 overflow-y-auto rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            {filteredSegments.length === 0 ? (
              <p className="py-6 text-center text-sm text-slate-500 dark:text-slate-400">
                No transcript segments match your search.
              </p>
            ) : (
              filteredSegments.map((seg) => {
                const isHighlighted = highlightedSegmentIds.includes(seg.id);
                return (
                  <div
                    key={seg.id}
                    ref={(el) => {
                      segmentRefs.current[seg.id] = el;
                    }}
                    data-highlighted={isHighlighted ? 'true' : 'false'}
                    className={`flex gap-3 rounded-md px-2.5 py-2 text-sm transition-colors ${
                      isHighlighted
                        ? 'bg-indigo-50 ring-1 ring-indigo-300 dark:bg-indigo-950/60 dark:ring-indigo-700'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                    }`}
                  >
                    <span className="shrink-0 font-mono text-xs font-medium text-indigo-600 dark:text-indigo-400">
                      {formatTimestamp(seg.start_time)}
                    </span>
                    <p className="text-slate-700 dark:text-slate-200">{seg.text}</p>
                  </div>
                );
              })
            )}
          </div>
        ) : (
          <div className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50/70 p-4 text-sm leading-relaxed text-slate-800 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-200">
            {transcript.full_text}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
