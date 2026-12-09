import { useState } from 'react';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Clock,
  FlaskConical,
  GitCompare,
  Layers,
  ListOrdered,
  Sigma,
  Sparkles,
} from 'lucide-react';
import { Alert } from '@/components/ui/Alert';
import { Badge } from '@/components/ui/Badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import type { AnalysisSourceReference, LectureUnderstanding } from '@/types/api';
import { formatTimestamp } from '@/utils/youtube';

function SourceTimestampLinks({
  refs,
  onNavigate,
}: {
  refs: AnalysisSourceReference[];
  onNavigate: (segmentIds: string[], startTime: number) => void;
}) {
  if (!refs.length) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {refs.map((ref, idx) => (
        <button
          key={`${ref.start_time}-${idx}`}
          type="button"
          onClick={() => onNavigate(ref.transcript_segment_ids, ref.start_time)}
          className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-mono text-xs font-medium text-indigo-700 transition-colors hover:bg-indigo-100 dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300 dark:hover:bg-indigo-900/70"
          title={ref.source_text || 'Jump to transcript segment'}
        >
          <Clock className="h-3 w-3" aria-hidden="true" />
          {formatTimestamp(ref.start_time)}–{formatTimestamp(ref.end_time)}
        </button>
      ))}
    </div>
  );
}

export function StructuredAnalysisViewer({
  understanding,
  onNavigateToSegment,
}: {
  understanding: LectureUnderstanding;
  onNavigateToSegment: (segmentIds: string[], startTime: number) => void;
}) {
  const [activeTab, setActiveTab] = useState<
    'overview' | 'topics' | 'concepts' | 'examples' | 'equations'
  >('overview');

  const coveragePct = Math.round(understanding.source_coverage * 100);
  const qr = understanding.quality_report;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <CardTitle>{understanding.main_topic}</CardTitle>
              <Badge variant="indigo">{understanding.subject}</Badge>
              <Badge variant="violet">Output: {understanding.output_language.toUpperCase()}</Badge>
              <Badge variant={qr.schema_validation_status === 'valid' ? 'emerald' : 'amber'}>
                Coverage {coveragePct}%
              </Badge>
            </div>
            <CardDescription className="mt-1">
              Teaching sequence preserved across {understanding.topic_sequence.length} topic(s),{' '}
              {understanding.concepts.length} concept(s), {understanding.examples.length}{' '}
              example(s), and {understanding.equations.length} equation(s).
            </CardDescription>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {/* Section Tabs */}
        <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-3 dark:border-slate-800">
          {(
            [
              ['overview', 'Overview & Sequence'],
              ['topics', `Topics (${understanding.topic_sequence.length})`],
              ['concepts', `Concepts & Defs (${understanding.concepts.length})`],
              ['examples', `Examples (${understanding.examples.length})`],
              ['equations', `Equations & Points (${understanding.equations.length})`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setActiveTab(key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                activeTab === key
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Quality Report Warnings */}
        {(qr.unsupported_claims.length > 0 || qr.uncertain_extractions.length > 0) && (
          <Alert variant="warning" title="Traceability & Uncertainty Notes">
            <ul className="list-disc pl-4 space-y-1 text-xs">
              {qr.unsupported_claims.map((c, idx) => (
                <li key={`u-${idx}`}>{c}</li>
              ))}
              {qr.uncertain_extractions.map((c, idx) => (
                <li key={`q-${idx}`}>{c}</li>
              ))}
            </ul>
          </Alert>
        )}

        {activeTab === 'overview' && (
          <div className="space-y-5">
            <div>
              <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Lecture Overview
              </h4>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                {understanding.overview}
              </p>
            </div>

            {understanding.learning_objectives.length > 0 && (
              <div>
                <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Learning Objectives
                </h4>
                <ul className="mt-2 space-y-1.5 text-sm text-slate-700 dark:text-slate-300">
                  {understanding.learning_objectives.map((obj, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
                      <span>{obj}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <h4 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                <ListOrdered className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                Preserved Teaching Sequence
              </h4>
              <div className="mt-2 space-y-2">
                {understanding.teaching_sequence.map((step) => (
                  <div
                    key={step.step_number}
                    className="rounded-lg border border-slate-200 p-3 dark:border-slate-800"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-slate-400">#{step.step_number}</span>
                      <Badge variant="neutral">{step.stage_type}</Badge>
                      <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                        {step.title}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      {step.summary}
                    </p>
                    <SourceTimestampLinks
                      refs={step.source_references}
                      onNavigate={onNavigateToSegment}
                    />
                  </div>
                ))}
              </div>
            </div>

            {understanding.conclusion && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Lecture Conclusion
                </h4>
                <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
                  {understanding.conclusion}
                </p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'topics' && (
          <div className="space-y-3">
            {understanding.topic_sequence.length === 0 ? (
              <p className="text-sm text-slate-500">No topic blocks extracted.</p>
            ) : (
              understanding.topic_sequence.map((topic) => (
                <div
                  key={topic.topic_id}
                  className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Layers className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                      <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {topic.sequence_number}. {topic.title}
                      </h4>
                    </div>
                    <span className="font-mono text-xs text-slate-500">
                      {formatTimestamp(topic.start_time)}–{formatTimestamp(topic.end_time)}
                    </span>
                  </div>
                  <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-300">
                    {topic.description}
                  </p>
                  {topic.subtopics.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {topic.subtopics.map((sub, i) => (
                        <Badge key={i} variant="neutral">
                          {sub}
                        </Badge>
                      ))}
                    </div>
                  )}
                  <SourceTimestampLinks
                    refs={topic.source_references}
                    onNavigate={onNavigateToSegment}
                  />
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'concepts' && (
          <div className="space-y-4">
            {understanding.concepts.map((concept) => (
              <div
                key={concept.concept_id}
                className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <BookOpen className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                    <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      {concept.sequence_number}. {concept.title}
                    </h4>
                  </div>
                  <Badge
                    variant={
                      concept.evidence_origin === 'transcript_supported' ? 'emerald' : 'amber'
                    }
                  >
                    {concept.evidence_origin}
                  </Badge>
                </div>
                {concept.definition && (
                  <p className="mt-2 rounded bg-slate-50 px-3 py-2 text-xs text-slate-700 dark:bg-slate-900 dark:text-slate-300">
                    <span className="font-semibold">Definition:</span> {concept.definition}
                  </p>
                )}
                <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">
                  {concept.detailed_explanation}
                </p>
                <SourceTimestampLinks
                  refs={concept.source_references}
                  onNavigate={onNavigateToSegment}
                />
              </div>
            ))}

            {understanding.definitions.length > 0 && (
              <div className="space-y-2 pt-2">
                <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Extracted Definitions
                </h4>
                {understanding.definitions.map((def) => (
                  <div
                    key={def.definition_id}
                    className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800"
                  >
                    <p className="font-semibold text-slate-900 dark:text-slate-100">{def.term}</p>
                    <p className="mt-1 text-slate-700 dark:text-slate-300">{def.definition}</p>
                    <SourceTimestampLinks
                      refs={def.source_references}
                      onNavigate={onNavigateToSegment}
                    />
                  </div>
                ))}
              </div>
            )}

            {understanding.comparisons.length > 0 && (
              <div className="space-y-2 pt-2">
                <h4 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  <GitCompare className="h-4 w-4 text-violet-500" />
                  Comparisons
                </h4>
                {understanding.comparisons.map((cmp) => (
                  <div
                    key={cmp.comparison_id}
                    className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800"
                  >
                    <p className="font-semibold">{cmp.title}</p>
                    <p className="mt-1 text-slate-700 dark:text-slate-300">{cmp.summary}</p>
                    <SourceTimestampLinks
                      refs={cmp.source_references}
                      onNavigate={onNavigateToSegment}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'examples' && (
          <div className="space-y-3">
            {understanding.examples.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No worked examples or demonstrations were extracted from this transcript.
              </p>
            ) : (
              understanding.examples.map((ex) => (
                <div
                  key={ex.example_id}
                  className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <FlaskConical className="h-4 w-4 text-sky-600 dark:text-sky-400" />
                      <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {ex.title}
                      </h4>
                    </div>
                    <Badge variant={ex.is_professor_provided ? 'emerald' : 'amber'}>
                      {ex.is_professor_provided ? 'Professor Provided' : 'Supplementary'}
                    </Badge>
                  </div>
                  <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">
                    {ex.problem_statement}
                  </p>
                  {ex.solution_steps.length > 0 && (
                    <ol className="mt-2 list-decimal space-y-1 pl-5 text-xs text-slate-600 dark:text-slate-400">
                      {ex.solution_steps.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ol>
                  )}
                  <SourceTimestampLinks
                    refs={ex.source_references}
                    onNavigate={onNavigateToSegment}
                  />
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'equations' && (
          <div className="space-y-4">
            {understanding.equations.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                No mathematical equations were extracted from this transcript.
              </p>
            ) : (
              understanding.equations.map((eq) => (
                <div
                  key={eq.equation_id}
                  className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Sigma className="h-4 w-4 text-violet-600 dark:text-violet-400" />
                      <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {eq.description}
                      </h4>
                    </div>
                    {eq.is_uncertain && (
                      <Badge variant="amber">
                        <AlertTriangle className="mr-1 h-3 w-3" />
                        Uncertain Notation
                      </Badge>
                    )}
                  </div>
                  <pre className="mt-2 overflow-x-auto rounded bg-slate-900 px-3 py-2 font-mono text-xs text-indigo-200">
                    {eq.latex_expression}
                  </pre>
                  {eq.uncertainty_note && (
                    <p className="mt-1.5 text-xs text-amber-700 dark:text-amber-300">
                      {eq.uncertainty_note}
                    </p>
                  )}
                  <SourceTimestampLinks
                    refs={eq.source_references}
                    onNavigate={onNavigateToSegment}
                  />
                </div>
              ))
            )}

            {understanding.important_points.length > 0 && (
              <div className="space-y-2 pt-2">
                <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Important Points &amp; Observations
                </h4>
                {understanding.important_points.map((pt) => (
                  <div
                    key={pt.point_id}
                    className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800"
                  >
                    <Badge variant="neutral" className="mb-1">
                      {pt.category}
                    </Badge>
                    <p className="text-slate-700 dark:text-slate-300">{pt.statement}</p>
                    <SourceTimestampLinks
                      refs={pt.source_references}
                      onNavigate={onNavigateToSegment}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
