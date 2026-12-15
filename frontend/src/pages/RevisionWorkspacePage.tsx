import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AppShell } from '@/components/layout/AppShell';
import {
  AlertTriangle,
  Award,
  Bell,
  BookOpen,
  Calendar as CalendarIcon,
  CheckCircle2,
  Flame,
  Layers,
  LayoutDashboard,
  RefreshCw,
  Settings as SettingsIcon,
  Shuffle,
  Sparkles,
  Target,
} from 'lucide-react';
import {
  CalendarView,
  QueueFilter,
  ReviewQueueItem,
  ReviewRating,
  RevisionCalendarResponse,
  RevisionDashboardResponse,
  revisionService,
  StudyPreferences,
  SubmitReviewResponse,
  WeakTopicItem,
} from '@/services/revisionService';

type RevisionTab = 'dashboard' | 'review' | 'weak-topics' | 'calendar' | 'progress' | 'settings';

const WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

export function RevisionWorkspacePage() {
  const [activeTab, setActiveTab] = useState<RevisionTab>('dashboard');
  const [dashboard, setDashboard] = useState<RevisionDashboardResponse | null>(null);
  const [queueItems, setQueueItems] = useState<ReviewQueueItem[]>([]);
  const [queueIndex, setQueueIndex] = useState<number>(0);
  const [revealed, setRevealed] = useState<boolean>(false);
  const [queueFilter, setQueueFilter] = useState<QueueFilter>('due');
  const [shuffleQueue, setShuffleQueue] = useState<boolean>(false);
  const [lastFeedback, setLastFeedback] = useState<SubmitReviewResponse | null>(null);

  const [weakTopics, setWeakTopics] = useState<WeakTopicItem[]>([]);
  const [calendarView, setCalendarView] = useState<CalendarView>('week');
  const [calendar, setCalendar] = useState<RevisionCalendarResponse | null>(null);
  const [prefs, setPrefs] = useState<StudyPreferences | null>(null);

  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  async function loadAll() {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [dash, q, wt, cal, pr] = await Promise.all([
        revisionService.getDashboard(),
        revisionService.getQueue({ queue_filter: queueFilter, shuffle: shuffleQueue }),
        revisionService.getWeakTopics(),
        revisionService.getCalendar(calendarView),
        revisionService.getPreferences(),
      ]);
      setDashboard(dash);
      setQueueItems(q.items);
      setQueueIndex(0);
      setRevealed(false);
      setWeakTopics(wt.items);
      setCalendar(cal);
      setPrefs(pr);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load revision workspace.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function reloadQueue(nextFilter = queueFilter, nextShuffle = shuffleQueue) {
    try {
      const q = await revisionService.getQueue({
        queue_filter: nextFilter,
        shuffle: nextShuffle,
      });
      setQueueItems(q.items);
      setQueueIndex(0);
      setRevealed(false);
      setLastFeedback(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to load review queue.');
    }
  }

  async function handleRateCard(rating: ReviewRating) {
    const current = queueItems[queueIndex];
    if (!current) return;
    setErrorMsg(null);
    try {
      const res = await revisionService.submitReview({
        flashcard_id: current.flashcard_id,
        rating,
        client_review_id: `${current.flashcard_id}:${current.review_count}:${rating}`,
      });
      setLastFeedback(res);
      const nextIdx = queueIndex + 1;
      if (nextIdx < queueItems.length) {
        setQueueIndex(nextIdx);
        setRevealed(false);
      } else {
        setQueueItems([]);
        setRevealed(false);
        setStatusMsg('Review queue completed for this session.');
      }
      const dash = await revisionService.getDashboard();
      setDashboard(dash);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to submit review.');
    }
  }

  async function handlePracticeTopic(topic: string, mode: 'quiz' | 'flashcards') {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const mat = await revisionService.generateTargetedPractice({
        topic,
        mode,
        count: 5,
        allow_external_transmission: false,
      });
      setStatusMsg(
        `Generated "${mat.title}" in Study Workspace (${mat.material_type}). Open Study Workspace to practice.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to generate targeted practice.');
    }
  }

  async function handleCalendarViewChange(view: CalendarView) {
    setCalendarView(view);
    try {
      const cal = await revisionService.getCalendar(view);
      setCalendar(cal);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to load calendar.');
    }
  }

  async function handleSavePreferences() {
    if (!prefs) return;
    setErrorMsg(null);
    try {
      const saved = await revisionService.updatePreferences(prefs);
      setPrefs(saved);
      setStatusMsg('Revision preferences saved.');
      const dash = await revisionService.getDashboard();
      setDashboard(dash);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to save preferences.');
    }
  }

  const currentCard = queueItems[queueIndex] ?? null;

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col gap-3 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.04)] lg:flex-row lg:items-center lg:justify-between dark:border-slate-800/90 dark:bg-slate-900/90 dark:shadow-none">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
              <RefreshCw className="h-3.5 w-3.5" />
              <span>Spaced Repetition &amp; Revision</span>
            </div>
            <h1 className="mt-2 text-2xl font-bold text-slate-900 dark:text-slate-100">
              Adaptive Revision &amp; Spaced Repetition
            </h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              Review due flashcards, target weak topics, and track your local study schedule.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {(
              [
                { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
                { id: 'review', label: 'Review Flashcards', icon: Layers },
                { id: 'weak-topics', label: 'Weak Topics', icon: Target },
                { id: 'calendar', label: 'Calendar', icon: CalendarIcon },
                { id: 'progress', label: 'Progress', icon: Award },
                { id: 'settings', label: 'Settings', icon: SettingsIcon },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium transition sm:text-sm ${
                    active
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:bg-slate-800'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {dashboard?.in_app_reminder && (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-900 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-200">
            <div className="flex items-center gap-2">
              <Bell className="h-4 w-4 shrink-0 text-indigo-600" />
              <span>{dashboard.in_app_reminder}</span>
            </div>
            <button
              type="button"
              onClick={() => setActiveTab('review')}
              className="shrink-0 whitespace-nowrap rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              Start Review
            </button>
          </div>
        )}

        {errorMsg && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {statusMsg && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{statusMsg}</span>
            </div>
            <Link to="/study" className="text-xs font-semibold underline">
              Open Study Workspace
            </Link>
          </div>
        )}

        {loading && !dashboard && (
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            Loading revision workspace...
          </div>
        )}

        {/* DASHBOARD TAB */}
        {activeTab === 'dashboard' && dashboard && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
              {[
                { label: 'Due Today', value: dashboard.due_today, tone: 'text-indigo-700' },
                { label: 'Overdue Cards', value: dashboard.overdue_cards, tone: 'text-rose-700' },
                { label: 'New Cards', value: dashboard.new_cards, tone: 'text-emerald-700' },
                { label: 'Learning', value: dashboard.learning_cards, tone: 'text-amber-700' },
                {
                  label: 'Reviewed Today',
                  value: dashboard.reviews_completed_today,
                  tone: 'text-slate-900 dark:text-slate-100',
                },
                {
                  label: 'Upcoming (7d)',
                  value: dashboard.upcoming_7_days,
                  tone: 'text-slate-700 dark:text-slate-200',
                },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm"
                >
                  <div className="text-xs font-medium text-slate-500 dark:text-slate-400">
                    {stat.label}
                  </div>
                  <div className={`mt-1 text-2xl font-bold ${stat.tone}`}>{stat.value}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Course Revision Load
                </h2>
                {dashboard.course_load.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                    No flashcards scheduled yet. Create flashcards in Study Workspace to begin.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {dashboard.course_load.map((c) => (
                      <li
                        key={c.course_name}
                        className="flex items-center justify-between rounded-xl border border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 px-3 py-2 text-sm"
                      >
                        <span className="font-medium text-slate-900 dark:text-slate-100">
                          {c.course_name}
                        </span>
                        <span className="text-xs text-slate-600 dark:text-slate-300">
                          {c.overdue_count} overdue • {c.due_count} due • {c.new_count} new
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Recent Review Activity
                </h2>
                {dashboard.recent_activity.length === 0 ? (
                  <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                    No review logs recorded yet. Start a flashcard review session to track activity.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {dashboard.recent_activity.slice(0, 6).map((act) => (
                      <li
                        key={act.id}
                        className="flex items-center justify-between gap-2 rounded-xl border border-slate-100 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 px-3 py-2 text-xs"
                      >
                        <span className="truncate font-medium text-slate-800 dark:text-slate-200">
                          {act.prompt}
                        </span>
                        <span className="shrink-0 rounded-full bg-indigo-100 px-2 py-0.5 font-semibold uppercase text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-300">
                          {act.rating}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          </div>
        )}

        {/* REVIEW FLASHCARDS TAB */}
        {activeTab === 'review' && (
          <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Queue filter"
                  value={queueFilter}
                  onChange={(e) => {
                    const next = e.target.value as QueueFilter;
                    setQueueFilter(next);
                    void reloadQueue(next, shuffleQueue);
                  }}
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm"
                >
                  <option value="due">Personalized Due Queue</option>
                  <option value="overdue">Overdue Only</option>
                  <option value="learning">Learning / Relearning</option>
                  <option value="new">New Cards</option>
                  <option value="review">Review Cards</option>
                  <option value="all">All Flashcards</option>
                </select>

                <button
                  type="button"
                  onClick={() => {
                    const next = !shuffleQueue;
                    setShuffleQueue(next);
                    void reloadQueue(queueFilter, next);
                  }}
                  className={`inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-xs font-medium ${
                    shuffleQueue
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-700'
                      : 'border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-200'
                  }`}
                >
                  <Shuffle className="h-3.5 w-3.5" />
                  Shuffle
                </button>
              </div>

              {queueItems.length > 0 && (
                <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
                  Card {queueIndex + 1} of {queueItems.length}
                </span>
              )}
            </div>

            {lastFeedback && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-900">
                Rated <strong>{lastFeedback.log.rating.toUpperCase()}</strong> • State:{' '}
                {lastFeedback.state.learning_state} • Next interval:{' '}
                {lastFeedback.state.interval_days < 1
                  ? `${Math.round(lastFeedback.state.interval_days * 24 * 60)} min`
                  : `${lastFeedback.state.interval_days} day(s)`}
              </div>
            )}

            {!currentCard ? (
              <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center">
                <Layers className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm font-medium text-slate-700 dark:text-slate-200">
                  No cards in this queue right now.
                </p>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Switch filter to &quot;All Flashcards&quot; or generate new decks in Study
                  Workspace.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
                    <span>
                      {currentCard.course_name || 'Course'} •{' '}
                      {currentCard.lecture_title || 'Lecture'}
                    </span>
                    <span className="rounded-full bg-white dark:bg-slate-900 px-2 py-0.5 font-semibold uppercase text-slate-700 dark:text-slate-200">
                      {currentCard.learning_state}
                      {currentCard.is_overdue ? ' (overdue)' : ''}
                    </span>
                  </div>

                  <div className="mt-4 text-lg font-semibold text-slate-900 dark:text-slate-100">
                    {currentCard.prompt}
                  </div>

                  {!revealed ? (
                    <button
                      type="button"
                      onClick={() => setRevealed(true)}
                      className="mt-6 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
                    >
                      Reveal Answer
                    </button>
                  ) : (
                    <div className="mt-5 space-y-4 border-t border-slate-200 dark:border-slate-800 pt-4">
                      <div className="text-base text-slate-800 dark:text-slate-200">
                        {currentCard.answer}
                      </div>
                      {currentCard.explanation && (
                        <p className="text-sm text-slate-600 dark:text-slate-300">
                          {currentCard.explanation}
                        </p>
                      )}

                      {currentCard.citations.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {currentCard.citations.map((cit, i) => (
                            <span
                              key={i}
                              className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs text-indigo-700"
                            >
                              <BookOpen className="h-3 w-3" />
                              {cit.lecture_title || 'Lecture'}
                              {cit.timestamp_label ? ` @ ${cit.timestamp_label}` : ''}
                            </span>
                          ))}
                        </div>
                      )}

                      <div className="grid grid-cols-2 gap-2 pt-2 sm:grid-cols-4">
                        <button
                          type="button"
                          onClick={() => handleRateCard('again')}
                          className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800 hover:bg-rose-100"
                        >
                          Again (10m)
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRateCard('hard')}
                          className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                        >
                          Hard
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRateCard('good')}
                          className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                        >
                          Good
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRateCard('easy')}
                          className="rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 hover:bg-indigo-100"
                        >
                          Easy
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* WEAK TOPICS TAB */}
        {activeTab === 'weak-topics' && (
          <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Evidence-Based Weak Topic Detection
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Topics require at least 3 observations across quizzes or flashcard reviews before
                being flagged.
              </p>
            </div>

            {weakTopics.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Not enough quiz or flashcard review observations yet.
              </p>
            ) : (
              <div className="space-y-3">
                {weakTopics.map((wt) => (
                  <div
                    key={`${wt.course_name}:${wt.topic}`}
                    className={`rounded-xl border p-4 ${
                      wt.is_weak
                        ? 'border-amber-300 bg-amber-50/50'
                        : 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {wt.topic}{' '}
                          <span className="text-xs font-normal text-slate-500 dark:text-slate-400">
                            ({wt.course_name})
                          </span>
                        </div>
                        <div className="text-xs text-slate-600 dark:text-slate-300">
                          Performance score: <strong>{wt.performance_score}%</strong> •{' '}
                          {wt.observation_count} observations
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handlePracticeTopic(wt.topic, 'quiz')}
                          className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          Practice Quiz
                        </button>
                        <button
                          type="button"
                          onClick={() => handlePracticeTopic(wt.topic, 'flashcards')}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:bg-slate-800/70"
                        >
                          <Layers className="h-3.5 w-3.5" />
                          Practice Flashcards
                        </button>
                      </div>
                    </div>

                    {wt.reasons.length > 0 && (
                      <ul className="mt-2 list-disc space-y-0.5 pl-5 text-xs text-slate-700 dark:text-slate-200">
                        {wt.reasons.map((r, idx) => (
                          <li key={idx}>{r}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* CALENDAR TAB */}
        {activeTab === 'calendar' && calendar && (
          <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Local Revision Calendar
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {calendar.start_date} to {calendar.end_date} ({calendar.timezone})
                </p>
              </div>
              <div className="flex gap-1.5">
                {(['day', 'week', 'month'] as CalendarView[]).map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => handleCalendarViewChange(v)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold uppercase ${
                      calendarView === v
                        ? 'bg-indigo-600 text-white'
                        : 'border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-200'
                    }`}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-7">
              {calendar.days.map((d) => (
                <div
                  key={d.date}
                  className={`rounded-xl border p-3 text-xs ${
                    d.is_completed
                      ? 'border-emerald-300 bg-emerald-50/60'
                      : 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70'
                  }`}
                >
                  <div className="flex items-center justify-between font-semibold text-slate-900 dark:text-slate-100">
                    <span>{d.date}</span>
                    <span className="uppercase text-slate-500 dark:text-slate-400">
                      {d.weekday}
                    </span>
                  </div>
                  <div className="mt-2 space-y-1 text-slate-700 dark:text-slate-200">
                    <div>Scheduled: {d.scheduled_reviews}</div>
                    {d.overdue_reviews > 0 && (
                      <div className="font-semibold text-rose-700">
                        Overdue: {d.overdue_reviews}
                      </div>
                    )}
                    <div>
                      Done: {d.completed_reviews}/{d.daily_target}
                    </div>
                    <div>Sessions: {d.completed_sessions}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* PROGRESS TAB */}
        {activeTab === 'progress' && dashboard && (
          <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Study Progress &amp; Metrics
            </h2>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {dashboard.progress.show_streaks && (
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-4">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                    <Flame className="h-4 w-4 text-amber-600" />
                    Active Study Streak
                  </div>
                  <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
                    {dashboard.progress.consecutive_active_days ?? 0} day(s)
                  </div>
                </div>
              )}
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">Cards Reviewed</div>
                <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
                  {dashboard.progress.total_cards_reviewed}
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  Raw Recall Rate (Good/Easy)
                </div>
                <div className="mt-1 text-2xl font-bold text-indigo-700">
                  {dashboard.progress.correct_recall_percent}%
                </div>
              </div>
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-4">
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  Daily Target Completion
                </div>
                <div className="mt-1 text-2xl font-bold text-emerald-700">
                  {dashboard.progress.daily_target_completion_percent}%
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/70 p-4 text-xs text-slate-600 dark:text-slate-300 space-y-1">
              <div className="font-semibold text-slate-800 dark:text-slate-200">
                Metric Definitions
              </div>
              {Object.entries(dashboard.progress.metric_definitions).map(([k, v]) => (
                <div key={k}>
                  <strong>{k}:</strong> {v}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SETTINGS TAB */}
        {activeTab === 'settings' && prefs && (
          <div className="space-y-4 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Revision Preferences
            </h2>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <label
                  className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                  htmlFor="pref-rev-limit"
                >
                  Daily Review Limit
                </label>
                <input
                  id="pref-rev-limit"
                  type="number"
                  min={1}
                  max={500}
                  value={prefs.daily_review_limit}
                  onChange={(e) =>
                    setPrefs({ ...prefs, daily_review_limit: Number(e.target.value) || 50 })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label
                  className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                  htmlFor="pref-new-limit"
                >
                  Daily New-Card Limit
                </label>
                <input
                  id="pref-new-limit"
                  type="number"
                  min={0}
                  max={200}
                  value={prefs.daily_new_limit}
                  onChange={(e) =>
                    setPrefs({ ...prefs, daily_new_limit: Number(e.target.value) || 0 })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label
                  className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                  htmlFor="pref-target"
                >
                  Daily Study Target
                </label>
                <input
                  id="pref-target"
                  type="number"
                  min={1}
                  max={500}
                  value={prefs.daily_study_target}
                  onChange={(e) =>
                    setPrefs({ ...prefs, daily_study_target: Number(e.target.value) || 20 })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label
                  className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                  htmlFor="pref-tz"
                >
                  Timezone (IANA)
                </label>
                <input
                  id="pref-tz"
                  type="text"
                  value={prefs.timezone}
                  onChange={(e) => setPrefs({ ...prefs, timezone: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label
                  className="block text-xs font-medium text-slate-700 dark:text-slate-200"
                  htmlFor="pref-max-int"
                >
                  Max Interval (days)
                </label>
                <input
                  id="pref-max-int"
                  type="number"
                  min={7}
                  max={3650}
                  value={prefs.max_interval_days}
                  onChange={(e) =>
                    setPrefs({ ...prefs, max_interval_days: Number(e.target.value) || 365 })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <span className="block text-xs font-medium text-slate-700 dark:text-slate-200">
                Preferred Study Days
              </span>
              <div className="mt-1.5 flex flex-wrap gap-2">
                {WEEKDAYS.map((day) => {
                  const active = prefs.preferred_study_days.includes(day);
                  return (
                    <button
                      key={day}
                      type="button"
                      onClick={() =>
                        setPrefs({
                          ...prefs,
                          preferred_study_days: active
                            ? prefs.preferred_study_days.filter((d) => d !== day)
                            : [...prefs.preferred_study_days, day],
                        })
                      }
                      className={`rounded-lg border px-3 py-1 text-xs font-semibold uppercase ${
                        active
                          ? 'border-indigo-600 bg-indigo-50 text-indigo-700'
                          : 'border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300'
                      }`}
                    >
                      {day}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-wrap gap-6 pt-2">
              <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
                <input
                  type="checkbox"
                  checked={prefs.show_streaks}
                  onChange={(e) => setPrefs({ ...prefs, show_streaks: e.target.checked })}
                />
                <span>Show study streaks</span>
              </label>
              <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
                <input
                  type="checkbox"
                  checked={prefs.reminders_enabled}
                  onChange={(e) => setPrefs({ ...prefs, reminders_enabled: e.target.checked })}
                />
                <span>Show optional in-app due reminders</span>
              </label>
            </div>

            <button
              type="button"
              onClick={handleSavePreferences}
              className="rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              Save Preferences
            </button>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default RevisionWorkspacePage;
