import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  BookOpen,
  Compass,
  Info,
  Lightbulb,
  TrendingUp,
} from 'lucide-react';
import {
  AnalyticsRange,
  InsightsOverviewResponse,
  insightsService,
  InsightsTrendsResponse,
  LearningCoverageResponse,
  LearningInsightItem,
  RecommendationItem,
  TopicMasteryItem,
} from '@/services/insightsService';
import { projectService } from '@/services/projectService';
import type { Project } from '@/types/api';

const MASTERY_STYLES: Record<TopicMasteryItem['mastery_level'], string> = {
  insufficient_evidence: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200',
  emerging: 'bg-rose-100 text-rose-800 dark:bg-rose-500/20 dark:text-rose-300',
  developing: 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300',
  proficient: 'bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-300',
  strong_evidence: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300',
};

const MASTERY_LABELS: Record<TopicMasteryItem['mastery_level'], string> = {
  insufficient_evidence: 'Insufficient Evidence',
  emerging: 'Emerging',
  developing: 'Developing',
  proficient: 'Proficient',
  strong_evidence: 'Strong Evidence',
};

export function InsightsPage() {
  const [range, setRange] = useState<AnalyticsRange>('30d');
  const [courseId, setCourseId] = useState<string>('');
  const [projects, setProjects] = useState<Project[]>([]);

  const [overview, setOverview] = useState<InsightsOverviewResponse | null>(null);
  const [trends, setTrends] = useState<InsightsTrendsResponse | null>(null);
  const [mastery, setMastery] = useState<TopicMasteryItem[]>([]);
  const [coverage, setCoverage] = useState<LearningCoverageResponse | null>(null);
  const [recommendations, setRecommendations] = useState<RecommendationItem[]>([]);
  const [insightsFeed, setInsightsFeed] = useState<LearningInsightItem[]>([]);

  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const cid = courseId || undefined;
        const [projRes, ovRes, trRes, mastRes, covRes, recRes, feedRes] = await Promise.all([
          projectService.list(50, 0).catch(() => ({ items: [] as Project[] })),
          insightsService.getOverview(range, cid),
          insightsService.getTrends(range, cid),
          insightsService.getMastery(range, cid),
          insightsService.getCoverage(range),
          insightsService.getRecommendations(range),
          insightsService.getFeed(range),
        ]);
        if (cancelled) return;
        setProjects(projRes.items || []);
        setOverview(ovRes);
        setTrends(trRes);
        setMastery(mastRes.items || []);
        setCoverage(covRes);
        setRecommendations(recRes.items || []);
        setInsightsFeed(feedRes.items || []);
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : 'Failed to load academic insights.');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [range, courseId]);

  return (
    <AppShell>
      <div className="min-w-0 space-y-6">
        <div className="flex flex-col gap-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] md:flex-row md:items-center md:justify-between dark:border-slate-800/90 dark:bg-slate-900/90 dark:shadow-none">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
              <BarChart3 className="h-3.5 w-3.5" />
              <span>Academic Insights</span>
            </div>
            <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
              Evidence-Based Learning Analytics
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              Track observed study activity, topic mastery indicators, learning gaps, and grounded
              next actions across your courses.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Filter by course"
              value={courseId}
              onChange={(e) => setCourseId(e.target.value)}
              className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
            >
              <option value="">All Courses</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>

            <div className="flex rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-1">
              {(
                [
                  { id: '7d', label: '7D' },
                  { id: '30d', label: '30D' },
                  { id: '90d', label: '90D' },
                  { id: 'all', label: 'All' },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setRange(opt.id)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    range === opt.id
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'text-slate-700 dark:text-slate-200 hover:bg-white dark:bg-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {loading && !overview && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            Loading academic insights...
          </div>
        )}

        {overview && (
          <>
            {/* Observed Facts vs Derived Metrics */}
            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Observed Activity ({overview.window_label})
                </h2>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Counts reflect recorded user interactions only
                </span>
              </div>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
                {[
                  {
                    label: 'Courses Active',
                    value: `${overview.observed_facts.courses_with_activity}/${overview.observed_facts.total_courses}`,
                  },
                  { label: 'Lectures', value: overview.observed_facts.total_lectures },
                  { label: 'Study Sessions', value: overview.observed_facts.total_study_sessions },
                  {
                    label: 'Quiz Answers',
                    value: overview.observed_facts.total_quiz_questions_answered,
                  },
                  {
                    label: 'Flashcard Reviews',
                    value: overview.observed_facts.total_flashcard_reviews,
                  },
                  {
                    label: 'Objective Accuracy (Derived)',
                    value:
                      overview.derived_metrics.objective_quiz_accuracy_percent !== null
                        ? `${overview.derived_metrics.objective_quiz_accuracy_percent}% (n=${overview.derived_metrics.objective_sample_size})`
                        : 'No attempts',
                  },
                ].map((stat) => (
                  <div
                    key={stat.label}
                    className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm"
                  >
                    <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                      {stat.label}
                    </div>
                    <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100">
                      {stat.value}
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Insights Feed & Next-Action Recommendations */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                <div className="flex items-center gap-2">
                  <Lightbulb className="h-4 w-4 text-amber-500" />
                  <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    Recent Learning Insights
                  </h2>
                </div>
                <div className="mt-3 space-y-2.5">
                  {insightsFeed.length === 0 ? (
                    <p className="text-sm text-slate-500 dark:text-slate-400">
                      No recent insights in this range yet. Complete a quiz or flashcard review to
                      surface learning observations.
                    </p>
                  ) : (
                    insightsFeed.map((ins) => (
                      <div
                        key={ins.insight_id}
                        className="rounded-xl border border-slate-100 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/70"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                            {ins.title}
                          </span>
                          <span className="text-xs text-slate-500 dark:text-slate-400">
                            n={ins.sample_size}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                          {ins.description}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </section>

              <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                <div className="flex items-center gap-2">
                  <Compass className="h-4 w-4 text-indigo-600" />
                  <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    Recommended Next Actions
                  </h2>
                </div>
                {recommendations.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                    No urgent recommendations right now. Keep reviewing at your own pace.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2.5">
                    {recommendations.map((rec) => (
                      <li
                        key={rec.recommendation_id}
                        className="flex flex-col gap-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-3 sm:flex-row sm:items-center sm:justify-between"
                      >
                        <div>
                          <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                            {rec.title}
                          </div>
                          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">
                            {rec.reason}
                          </p>
                        </div>
                        <Link
                          to={rec.destination_route}
                          className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                        >
                          <span>{rec.action_label}</span>
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>

            {/* Learning Progress Trends */}
            {trends && (
              <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <TrendingUp className="h-4 w-4 text-indigo-600" />
                    <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                      Learning Progress Trends ({trends.window_label})
                    </h2>
                  </div>
                  <span className="text-xs text-slate-500 dark:text-slate-400">
                    Timezone: {trends.timezone}
                  </span>
                </div>

                {trends.points.length === 0 ? (
                  <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
                    No daily study or quiz activity recorded in this time window.
                  </p>
                ) : (
                  <div className="mt-4 overflow-x-auto">
                    <div className="flex min-w-[420px] items-end gap-3 border-b border-slate-200 dark:border-slate-800 pb-3 pt-4">
                      {trends.points.slice(-14).map((pt) => {
                        const activityHeight = Math.min(
                          100,
                          Math.max(12, (pt.quiz_questions_attempted + pt.flashcard_reviews) * 12),
                        );
                        return (
                          <div
                            key={pt.date}
                            className="flex flex-1 flex-col items-center gap-1.5 text-center"
                            title={`${pt.date}: ${pt.quiz_questions_attempted} quiz Qs, ${pt.flashcard_reviews} card reviews, accuracy: ${pt.objective_accuracy_percent !== null ? `${pt.objective_accuracy_percent}%` : 'N/A'}`}
                          >
                            <div className="text-[11px] font-medium text-slate-700 dark:text-slate-200">
                              {pt.objective_accuracy_percent !== null
                                ? `${pt.objective_accuracy_percent}%`
                                : '—'}
                            </div>
                            <div
                              className="w-full max-w-[32px] rounded-t-md bg-indigo-500"
                              style={{ height: `${activityHeight}px` }}
                            />
                            <div className="text-[10px] text-slate-500 dark:text-slate-400">
                              {pt.date.slice(5)}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                    <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                      Bar height reflects daily quiz + flashcard interactions; labels above bars
                      show objective quiz accuracy (&quot;—&quot; indicates no objective attempts
                      that day).
                    </p>
                  </div>
                )}
              </section>
            )}

            {/* Course-wise Performance */}
            <section className="min-w-0 overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
              <div className="flex items-center gap-2">
                <BookOpen className="h-4 w-4 text-indigo-600" />
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Course-Wise Analytics
                </h2>
              </div>
              {overview.course_breakdown.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                  No courses found yet. Create a course and add lectures to track analytics.
                </p>
              ) : (
                <div className="mt-3 w-full max-w-full overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 dark:border-slate-800 text-xs uppercase text-slate-500 dark:text-slate-400">
                        <th className="py-2 pr-4">Course</th>
                        <th className="py-2 pr-4">Lectures (Indexed)</th>
                        <th className="py-2 pr-4">Sessions</th>
                        <th className="py-2 pr-4">Objective Accuracy</th>
                        <th className="py-2 pr-4">Card Reviews</th>
                        <th className="py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {overview.course_breakdown.map((c) => (
                        <tr key={c.course_id}>
                          <td className="py-2.5 pr-4 font-medium text-slate-900 dark:text-slate-100">
                            {c.course_name}
                          </td>
                          <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-300">
                            {c.lectures_total} ({c.lectures_indexed})
                          </td>
                          <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-300">
                            {c.study_sessions_count}
                          </td>
                          <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-300">
                            {c.objective_accuracy_percent !== null
                              ? `${c.objective_accuracy_percent}% (n=${c.objective_questions_answered})`
                              : 'No attempts'}
                          </td>
                          <td className="py-2.5 pr-4 text-slate-600 dark:text-slate-300">
                            {c.flashcard_reviews_count}
                          </td>
                          <td className="py-2.5 text-xs uppercase text-slate-600 dark:text-slate-300">
                            {c.coverage_status.replace('_', ' ')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Topic Mastery Evidence & Coverage Gaps */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Topic Mastery Evidence
                </h2>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Application-derived indicators requiring at least 4 recorded observations.
                </p>
                {mastery.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                    No topic-level observations recorded in this window.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2.5">
                    {mastery.map((m) => (
                      <li
                        key={`${m.course_name}:${m.topic}`}
                        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                            {m.topic}
                            {m.course_name && m.course_name !== m.topic ? (
                              <span className="ml-1.5 text-xs font-normal text-slate-500 dark:text-slate-400">
                                ({m.course_name})
                              </span>
                            ) : null}
                          </span>
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              MASTERY_STYLES[m.mastery_level]
                            }`}
                          >
                            {MASTERY_LABELS[m.mastery_level]}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                          {m.explanation}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              {coverage && (
                <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                  <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    Learning Coverage &amp; Gaps
                  </h2>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {coverage.limitation_note}
                  </p>
                  {coverage.topic_gaps.length === 0 ? (
                    <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                      No topic gaps flagged for the selected window.
                    </p>
                  ) : (
                    <ul className="mt-3 space-y-2">
                      {coverage.topic_gaps.map((g, idx) => (
                        <li
                          key={`${g.course_name}:${g.topic}:${idx}`}
                          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-3 text-xs"
                        >
                          <div className="font-semibold text-slate-900 dark:text-slate-100">
                            {g.topic} ({g.course_name}) —{' '}
                            <span className="uppercase text-indigo-700">
                              {g.gap_type.replaceAll('_', ' ')}
                            </span>
                          </div>
                          <p className="mt-0.5 text-slate-600 dark:text-slate-300">{g.detail}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              )}
            </div>

            <div className="flex items-start gap-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" />
              <div className="space-y-0.5">
                {overview.limitations.map((lim, i) => (
                  <div key={i}>{lim}</div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

export default InsightsPage;
