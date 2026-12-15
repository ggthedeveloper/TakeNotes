import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ProtectedRoute } from '@/components/common/ProtectedRoute';
import { InsightsPage } from '@/pages/InsightsPage';
import { LibraryAssistantPage } from '@/pages/LibraryAssistantPage';
import { RevisionWorkspacePage } from '@/pages/RevisionWorkspacePage';
import { StudyWorkspacePage } from '@/pages/StudyWorkspacePage';
import { useAuthStore } from '@/stores/authStore';

vi.mock('@/services/authService', () => ({
  authService: {
    me: vi.fn().mockResolvedValue({
      id: 'u1',
      name: 'Ada',
      email: 'ada@example.com',
      is_active: true,
      preferred_language: 'en',
      onboarding_status: 'completed',
      onboarding_step: 4,
      onboarding_completed_at: null,
      created_at: '',
      updated_at: '',
    }),
  },
}));
vi.mock('@/services/projectService', () => ({
  projectService: { list: vi.fn().mockResolvedValue({ items: [] }) },
}));
vi.mock('@/services/ragService', () => ({
  ragService: { listConversations: vi.fn().mockResolvedValue({ items: [], total: 0 }) },
}));
vi.mock('@/services/studyService', () => ({
  studyService: {
    listMaterials: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    listSessions: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  },
}));
vi.mock('@/services/revisionService', () => ({
  revisionService: {
    getDashboard: vi.fn().mockResolvedValue({
      due_today: 0,
      overdue_cards: 0,
      new_cards: 0,
      learning_cards: 0,
      review_cards: 0,
      total_scheduled: 0,
      reviews_completed_today: 0,
      upcoming_7_days: 0,
      course_load: [],
      weak_topics: [],
      recent_activity: [],
      in_app_reminder: null,
      progress: {
        show_streaks: true,
        consecutive_active_days: 0,
        total_completed_sessions: 0,
        total_cards_reviewed: 0,
        correct_recall_percent: 0,
        daily_target: 20,
        daily_target_completion_percent: 0,
        metric_definitions: {},
      },
    }),
    getQueue: vi.fn().mockResolvedValue({
      items: [],
      total: 0,
      counts: { overdue: 0, due_today: 0, learning: 0, new: 0, total_cards: 0, reviewed_today: 0 },
    }),
    getWeakTopics: vi.fn().mockResolvedValue({ items: [], weak_count: 0 }),
    getCalendar: vi.fn().mockResolvedValue({
      view: 'week',
      timezone: 'UTC',
      start_date: '2026-12-14',
      end_date: '2026-12-20',
      days: [],
    }),
    getPreferences: vi.fn().mockResolvedValue({
      daily_review_limit: 50,
      daily_new_limit: 20,
      daily_study_target: 20,
      preferred_study_days: ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'],
      timezone: 'UTC',
      quiet_hours_start: null,
      quiet_hours_end: null,
      max_interval_days: 365,
      show_streaks: true,
      reminders_enabled: true,
    }),
  },
}));
vi.mock('@/services/insightsService', () => ({
  insightsService: {
    getOverview: vi.fn().mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      observed_facts: {
        total_courses: 0,
        courses_with_activity: 0,
        total_lectures: 0,
        indexed_sources: 0,
        total_study_sessions: 0,
        total_quizzes_attempted: 0,
        total_quiz_questions_answered: 0,
        total_flashcard_reviews: 0,
        active_study_days: 0,
      },
      derived_metrics: { objective_quiz_accuracy_percent: null, objective_sample_size: 0 },
      course_breakdown: [],
      recent_activity: [],
      limitations: [],
    }),
    getTrends: vi.fn().mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      timezone: 'UTC',
      points: [],
    }),
    getMastery: vi.fn().mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      min_observations: 4,
      total: 0,
      items: [],
    }),
    getCoverage: vi.fn().mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      courses: [],
      topic_gaps: [],
      limitation_note: 'No data yet.',
    }),
    getRecommendations: vi.fn().mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      items: [],
    }),
    getFeed: vi.fn().mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      items: [],
    }),
  },
}));

function renderAt(path: string) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/login" element={<div>Login Screen</div>} />
          <Route
            path="/library"
            element={
              <ProtectedRoute>
                <LibraryAssistantPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/study"
            element={
              <ProtectedRoute>
                <StudyWorkspacePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/revision"
            element={
              <ProtectedRoute>
                <RevisionWorkspacePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/insights"
            element={
              <ProtectedRoute>
                <InsightsPage />
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('RAG-10 Frontend Route Protection & Workspace Navigation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('redirects unauthenticated users to /login for protected RAG routes', () => {
    useAuthStore.setState({ token: null, user: null });
    renderAt('/insights');
    expect(screen.getByText(/Login Screen/i)).toBeInTheDocument();
  });

  it('renders /library, /study, /revision, and /insights when authenticated', async () => {
    useAuthStore.setState({
      token: 'valid-token',
      user: {
        id: 'u1',
        name: 'Ada',
        email: 'ada@example.com',
        is_active: true,
        preferred_language: 'en',
        onboarding_status: 'completed',
        onboarding_step: 4,
        onboarding_completed_at: null,
        created_at: '',
        updated_at: '',
      },
    });

    for (const [route, heading] of [
      ['/library', /Ask My Library/i],
      ['/study', /Summaries, Flashcards & Practice Quizzes/i],
      ['/revision', /Adaptive Revision & Spaced Repetition/i],
      ['/insights', /Evidence-Based Learning Analytics/i],
    ] as const) {
      const { unmount } = renderAt(route);
      expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument();
      unmount();
    }
  });
});
