import { useEffect, useMemo, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  FileText,
  Layers,
  PlayCircle,
  Search,
  Sigma,
  Sparkles,
} from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { Spinner } from '@/components/ui/Spinner';
import { NotesViewer } from '@/features/notes/NotesViewer';
import { useLectureAnalysisQuery } from '@/hooks/useAnalysis';
import { useTranscriptQuery } from '@/hooks/useIngestion';
import { useNotesDocumentQuery } from '@/hooks/useNotes';
import type { DemoLectureSummary } from '@/types/api';
import { formatDuration, formatTimestamp } from '@/utils/youtube';

interface DemoSampleLectureExplorerProps {
  lectures: DemoLectureSummary[];
  selectedLectureIndex: number;
  onSelectLectureIndex: (index: number) => void;
  combinedNotesDocumentId?: string | null;
  mode: 'player_transcript' | 'comparison';
}

export function DemoSampleLectureExplorer({
  lectures,
  selectedLectureIndex,
  onSelectLectureIndex,
  combinedNotesDocumentId,
  mode,
}: DemoSampleLectureExplorerProps) {
  const activeLecture = lectures[selectedLectureIndex] ?? lectures[0] ?? null;
  const transcriptQuery = useTranscriptQuery(activeLecture?.id ?? '');
  const analysisQuery = useLectureAnalysisQuery(activeLecture?.id ?? '');

  const [docScope, setDocScope] = useState<'lecture' | 'combined'>('lecture');
  const activeNotesId =
    docScope === 'combined' && combinedNotesDocumentId
      ? combinedNotesDocumentId
      : (activeLecture?.notes_document_id ?? '');
  const notesQuery = useNotesDocumentQuery(activeNotesId);

  const [selectedSegmentIdx, setSelectedSegmentIdx] = useState(0);
  const [searchQuery, setSearchQuery] = useState('');
  const [mobileCompareTab, setMobileCompareTab] = useState<'transcript' | 'notes'>('notes');

  const segments = useMemo(
    () => transcriptQuery.data?.segments ?? [],
    [transcriptQuery.data?.segments],
  );
  const understanding = analysisQuery.data?.structured_output ?? null;

  useEffect(() => {
    setSelectedSegmentIdx(0);
    setSearchQuery('');
  }, [activeLecture?.id]);

  const filteredSegments = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return segments;
    return segments.filter((seg) => seg.text.toLowerCase().includes(q));
  }, [searchQuery, segments]);

  const activeSegment = segments[selectedSegmentIdx] ?? segments[0] ?? null;

  const linkedEquations = useMemo(() => {
    if (!understanding || !activeSegment) return [];
    return understanding.equations.filter((eq) =>
      eq.source_references.some((ref) => ref.transcript_segment_ids.includes(activeSegment.id)),
    );
  }, [understanding, activeSegment]);

  const linkedConcepts = useMemo(() => {
    if (!understanding || !activeSegment) return [];
    return understanding.concepts.filter((c) =>
      c.source_references.some((ref) => ref.transcript_segment_ids.includes(activeSegment.id)),
    );
  }, [understanding, activeSegment]);

  const jumpToTime = (startTime: number, segmentIds: string[]) => {
    if (segmentIds.length > 0) {
      const idx = segments.findIndex((s) => segmentIds.includes(s.id));
      if (idx >= 0) {
        setSelectedSegmentIdx(idx);
        return;
      }
    }
    const idxByTime = segments.findIndex(
      (s) => startTime >= s.start_time && startTime <= s.end_time,
    );
    if (idxByTime >= 0) {
      setSelectedSegmentIdx(idxByTime);
    }
  };

  if (!activeLecture) {
    return (
      <Alert variant="warning" title="No Sample Lectures Found">
        Initialize the demo course first to explore Linear Algebra lectures offline.
      </Alert>
    );
  }

  return (
    <div className="space-y-5">
      {/* Lecture Switcher */}
      <div className="grid gap-3 sm:grid-cols-2" role="group" aria-label="Sample Lectures">
        {lectures.map((lec, idx) => {
          const isSelected = idx === selectedLectureIndex;
          return (
            <button
              key={lec.id}
              type="button"
              onClick={() => onSelectLectureIndex(idx)}
              aria-pressed={isSelected}
              className={`rounded-xl border p-4 text-left transition ${
                isSelected
                  ? 'border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-500/30 dark:border-indigo-400 dark:bg-indigo-950/40'
                  : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Badge variant={isSelected ? 'indigo' : 'neutral'}>
                  Lecture {lec.playlist_position}
                </Badge>
                <Badge variant="violet">SAMPLE CONTENT</Badge>
              </div>
              <p className="mt-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                {lec.title}
              </p>
              <p className="mt-1 inline-flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                Sample duration: {formatDuration(lec.duration_seconds)} &bull; Offline Fixture
              </p>
            </button>
          );
        })}
      </div>

      {/* Offline Sample Lecture Player Card */}
      {mode === 'player_transcript' && (
        <Card className="border-indigo-200/80 dark:border-indigo-900">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <PlayCircle className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
                <CardTitle className="text-base">{activeLecture.title}</CardTitle>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant="violet">SAMPLE CONTENT • OFFLINE PLAYER</Badge>
                <Badge variant="neutral">{formatDuration(activeLecture.duration_seconds)}</Badge>
              </div>
            </div>
            <CardDescription>
              Offline synchronized segment deck — no external YouTube stream or internet connection
              needed.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {transcriptQuery.isLoading ? (
              <Spinner label="Loading offline sample lecture..." />
            ) : transcriptQuery.error ? (
              <Alert variant="error">Could not load sample transcript.</Alert>
            ) : (
              <>
                {/* Simulated Lecture Stage */}
                <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 text-slate-100 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                    <span className="font-mono text-indigo-300">
                      Segment {selectedSegmentIdx + 1} of {segments.length} &bull;{' '}
                      {activeSegment
                        ? `${formatTimestamp(activeSegment.start_time)} – ${formatTimestamp(
                            activeSegment.end_time,
                          )}`
                        : '00:00'}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                      Deterministic Local Fixture
                    </span>
                  </div>

                  <p className="mt-3 text-sm leading-relaxed text-slate-100 sm:text-base">
                    {activeSegment?.text}
                  </p>

                  {/* Timeline Scrubbing Buttons */}
                  <div
                    className="mt-4 flex flex-wrap gap-1.5"
                    role="group"
                    aria-label="Transcript Timeline Segments"
                  >
                    {segments.map((seg, idx) => {
                      const active = idx === selectedSegmentIdx;
                      return (
                        <button
                          key={seg.id}
                          type="button"
                          onClick={() => setSelectedSegmentIdx(idx)}
                          aria-current={active ? 'true' : undefined}
                          className={`rounded-md px-2 py-1 font-mono text-[11px] transition ${
                            active
                              ? 'bg-indigo-500 font-semibold text-white'
                              : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                          }`}
                        >
                          {formatTimestamp(seg.start_time)}
                        </button>
                      );
                    })}
                  </div>

                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={selectedSegmentIdx <= 0}
                      leftIcon={<ChevronLeft className="h-3.5 w-3.5" />}
                      onClick={() => setSelectedSegmentIdx((i) => Math.max(0, i - 1))}
                    >
                      Previous Segment
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={selectedSegmentIdx >= segments.length - 1}
                      rightIcon={<ChevronRight className="h-3.5 w-3.5" />}
                      onClick={() =>
                        setSelectedSegmentIdx((i) => Math.min(segments.length - 1, i + 1))
                      }
                    >
                      Next Segment
                    </Button>
                  </div>
                </div>

                {/* Linked Explanation & Equations for Active Segment */}
                {(linkedConcepts.length > 0 || linkedEquations.length > 0) && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {linkedConcepts.length > 0 && (
                      <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-3.5 dark:border-indigo-900/60 dark:bg-indigo-950/20">
                        <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
                          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                          Linked Explanation ({linkedConcepts[0].title})
                        </div>
                        <p className="mt-1.5 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                          {linkedConcepts[0].definition}
                        </p>
                      </div>
                    )}
                    {linkedEquations.length > 0 && (
                      <div className="rounded-xl border border-violet-200 bg-violet-50/50 p-3.5 dark:border-violet-900/60 dark:bg-violet-950/20">
                        <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-violet-700 dark:text-violet-300">
                          <Sigma className="h-3.5 w-3.5" aria-hidden="true" />
                          Sample Equation
                        </div>
                        <p className="mt-1 text-xs font-medium text-slate-800 dark:text-slate-200">
                          {linkedEquations[0].description}
                        </p>
                        <pre className="mt-1.5 overflow-x-auto rounded bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-emerald-300">
                          {linkedEquations[0].latex_expression}
                        </pre>
                      </div>
                    )}
                  </div>
                )}

                {/* Topic Navigation Chips */}
                {understanding && understanding.topic_sequence.length > 0 && (
                  <div>
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                      Topic Navigation
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {understanding.topic_sequence.map((topic) => (
                        <button
                          key={topic.topic_id}
                          type="button"
                          onClick={() =>
                            jumpToTime(
                              topic.start_time,
                              topic.source_references.flatMap((r) => r.transcript_segment_ids),
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-indigo-400 hover:bg-indigo-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                        >
                          <span className="font-mono text-[11px] text-indigo-600 dark:text-indigo-400">
                            {formatTimestamp(topic.start_time)}
                          </span>
                          <span>{topic.title}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Searchable Timestamped Transcript List */}
                <div className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
                      <FileText className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                      Timestamped Transcript ({filteredSegments.length} segments)
                    </h3>
                    <div className="relative w-full sm:w-64">
                      <Search
                        className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400"
                        aria-hidden="true"
                      />
                      <input
                        type="search"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        placeholder="Search demo transcript..."
                        aria-label="Search demo transcript"
                        className="w-full rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                      />
                    </div>
                  </div>

                  <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                    {filteredSegments.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                        No transcript segments matched &ldquo;{searchQuery}&rdquo;.
                      </p>
                    ) : (
                      filteredSegments.map((seg) => {
                        const isSelected = activeSegment?.id === seg.id;
                        return (
                          <button
                            key={seg.id}
                            type="button"
                            onClick={() => {
                              const realIdx = segments.findIndex((s) => s.id === seg.id);
                              if (realIdx >= 0) setSelectedSegmentIdx(realIdx);
                            }}
                            className={`flex w-full items-start gap-3 rounded-lg border p-3 text-left transition ${
                              isSelected
                                ? 'border-indigo-500 bg-indigo-50/70 dark:border-indigo-400 dark:bg-indigo-950/40'
                                : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900'
                            }`}
                          >
                            <span className="shrink-0 rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-medium text-indigo-700 dark:bg-slate-800 dark:text-indigo-300">
                              {formatTimestamp(seg.start_time)}
                            </span>
                            <span className="text-xs leading-relaxed text-slate-700 sm:text-sm dark:text-slate-200">
                              {seg.text}
                            </span>
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* Side-by-Side / Tabbed Transcript-to-Notes Comparison */}
      {mode === 'comparison' && (
        <div className="space-y-4">
          <Alert variant="info" title="Deterministic Demo Fixture Comparison">
            Side-by-side view pairing raw professor-style transcript segments on the left with the
            structured demo NotesDocument (topic headings, definitions, equations, worked examples,
            diagrams, and playlist synthesis) on the right.
          </Alert>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant={docScope === 'lecture' ? 'primary' : 'secondary'}
                onClick={() => setDocScope('lecture')}
              >
                Lecture {activeLecture.playlist_position} Notes
              </Button>
              {combinedNotesDocumentId && (
                <Button
                  size="sm"
                  variant={docScope === 'combined' ? 'primary' : 'secondary'}
                  leftIcon={<Layers className="h-3.5 w-3.5" />}
                  onClick={() => setDocScope('combined')}
                >
                  Combined Playlist Synthesis
                </Button>
              )}
            </div>

            {/* Responsive Mobile Tab Toggle */}
            <div className="inline-flex rounded-lg border border-slate-200 p-0.5 lg:hidden dark:border-slate-700">
              <button
                type="button"
                onClick={() => setMobileCompareTab('transcript')}
                className={`rounded-md px-3 py-1 text-xs font-medium ${
                  mobileCompareTab === 'transcript'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 dark:text-slate-300'
                }`}
              >
                Original Transcript
              </button>
              <button
                type="button"
                onClick={() => setMobileCompareTab('notes')}
                className={`rounded-md px-3 py-1 text-xs font-medium ${
                  mobileCompareTab === 'notes'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 dark:text-slate-300'
                }`}
              >
                Structured Study Notes
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Left Column: Original Transcript */}
            <Card
              className={`lg:col-span-5 ${
                mobileCompareTab === 'transcript' ? 'block' : 'hidden lg:block'
              }`}
            >
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">Original Transcript</CardTitle>
                  <Badge variant="neutral">Raw Lecture Structure</Badge>
                </div>
                <CardDescription>
                  Click any timestamped note citation on the right to highlight its source segment.
                </CardDescription>
              </CardHeader>
              <CardContent className="max-h-[680px] space-y-2.5 overflow-y-auto pr-1">
                {transcriptQuery.isLoading ? (
                  <Spinner label="Loading transcript..." />
                ) : (
                  segments.map((seg, idx) => {
                    const isHighlighted = idx === selectedSegmentIdx;
                    return (
                      <button
                        key={seg.id}
                        type="button"
                        onClick={() => setSelectedSegmentIdx(idx)}
                        className={`block w-full rounded-lg border p-3 text-left transition ${
                          isHighlighted
                            ? 'border-indigo-500 bg-indigo-50/70 dark:border-indigo-400 dark:bg-indigo-950/40'
                            : 'border-slate-200 bg-slate-50/60 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/50'
                        }`}
                      >
                        <span className="font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                          [{formatTimestamp(seg.start_time)} – {formatTimestamp(seg.end_time)}]
                        </span>
                        <p className="mt-1 text-xs leading-relaxed text-slate-700 sm:text-sm dark:text-slate-300">
                          {seg.text}
                        </p>
                      </button>
                    );
                  })
                )}
              </CardContent>
            </Card>

            {/* Right Column: Structured Study Notes */}
            <Card
              className={`lg:col-span-7 ${
                mobileCompareTab === 'notes' ? 'block' : 'hidden lg:block'
              }`}
            >
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">Structured Study Notes</CardTitle>
                  <Badge variant="violet">Demo Fixture • {docScope}</Badge>
                </div>
                <CardDescription>
                  Topic headings, definitions, LaTeX equations, worked examples, diagrams &amp;
                  revision flashcards.
                </CardDescription>
              </CardHeader>
              <CardContent className="max-h-[680px] overflow-y-auto pr-1">
                {notesQuery.isLoading ? (
                  <Spinner label="Loading structured study notes..." />
                ) : notesQuery.error ? (
                  <Alert variant="error">Could not load demo notes document.</Alert>
                ) : notesQuery.data?.document_content ? (
                  <NotesViewer
                    doc={notesQuery.data.document_content}
                    onSeekTimestamp={(startTime, segIds) => {
                      jumpToTime(startTime, segIds);
                      setMobileCompareTab('transcript');
                    }}
                  />
                ) : null}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
