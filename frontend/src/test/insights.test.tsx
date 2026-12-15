import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { InsightsPage } from '@/pages/InsightsPage';
import { useAuthStore } from '@/stores/authStore';

const mockListProjects = vi.fn();
const mockGetOverview = vi.fn();
const mockGetTrends = vi.fn();
const mockGetMastery = vi.fn();
const mockGetCoverage = vi.fn();
const mockGetRecommendations = vi.fn();
const mockGetFeed = vi.fn();

vi.mock('@/services/projectService', () => ({
  projectService: {
    list: (...args: unknown[]) => mockListProjects(...args),
  },
}));

vi.mock('@/services/insightsService', () => ({
  insightsService: {
    getOverview: (...args: unknown[]) => mockGetOverview(...args),
    getTrends: (...args: unknown[]) => mockGetTrends(...args),
    getMastery: (...args: unknown[]) => mockGetMastery(...args),
    getCoverage: (...args: unknown[]) => mockGetCoverage(...args),
    getRecommendations: (...args: unknown[]) => mockGetRecommendations(...args),
    getFeed: (...args: unknown[]) => mockGetFeed(...args),
  },
}));

function renderInsightsPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/insights']}>
        <Routes>
          <Route path="/insights" element={<InsightsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('InsightsPage (RAG-9)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({
      token: 'test-token',
      user: {
        id: 'user-1',
        name: 'Ada Lovelace',
        email: 'ada@example.com',
        is_active: true,
        preferred_language: 'en',
        onboarding_status: 'completed',
        onboarding_step: 4,
        onboarding_completed_at: null,
        created_at: '2026-12-01T00:00:00Z',
        updated_at: '2026-12-01T00:00:00Z',
      },
    });
    mockListProjects.mockResolvedValue({
      items: [
        { id: 'c1', title: 'Linear Algebra', description: '', created_at: '', updated_at: '' },
      ],
    });
    mockGetOverview.mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      observed_facts: {
        total_courses: 2,
        courses_with_activity: 1,
        total_lectures: 4,
        indexed_sources: 2,
        total_study_sessions: 3,
        total_quizzes_attempted: 2,
        total_quiz_questions_answered: 8,
        total_flashcard_reviews: 5,
        active_study_days: 3,
      },
      derived_metrics: {
        objective_quiz_accuracy_percent: 75.0,
        objective_sample_size: 8,
      },
      course_breakdown: [
        {
          course_id: 'c1',
          course_name: 'Linear Algebra',
          lectures_total: 2,
          lectures_indexed: 2,
          study_sessions_count: 3,
          objective_questions_answered: 8,
          objective_accuracy_percent: 75.0,
          flashcard_reviews_count: 5,
          total_observations: 13,
          coverage_status: 'active',
        },
      ],
      recent_activity: [],
      limitations: ['Generated summaries are not counted until interacted with.'],
    });
    mockGetTrends.mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      timezone: 'UTC',
      points: [
        {
          date: '2026-12-14',
          quiz_questions_attempted: 4,
          objective_accuracy_percent: 75.0,
          flashcard_reviews: 2,
          sessions_completed: 1,
        },
      ],
    });
    mockGetMastery.mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      min_observations: 4,
      total: 1,
      items: [
        {
          topic: 'Eigenvalues',
          course_id: 'c1',
          course_name: 'Linear Algebra',
          mastery_level: 'proficient',
          observation_count: 8,
          objective_attempts: 8,
          objective_correct: 6,
          objective_accuracy_percent: 75.0,
          flashcard_reviews: 0,
          distinct_sessions: 3,
          weighted_score: 75.0,
          recent_trend: 'improving',
          last_observed_at: '2026-12-14T10:00:00Z',
          explanation: 'Proficient: 8 objective questions answered across 3 sessions.',
          is_derived_indicator: true,
        },
      ],
    });
    mockGetCoverage.mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      courses: [],
      topic_gaps: [
        {
          topic: 'Matrices',
          course_name: 'Linear Algebra',
          gap_type: 'insufficient_practice',
          observation_count: 1,
          detail: 'Only 1 observation(s); more practice needed.',
        },
      ],
      limitation_note: 'Lack of activity does not imply poor understanding.',
    });
    mockGetRecommendations.mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      items: [
        {
          recommendation_id: 'rec-1',
          category: 'due_flashcards',
          title: 'Review due flashcards',
          reason: 'You have 2 due flashcards today.',
          priority_score: 80,
          course_name: null,
          topic: null,
          lecture_title: null,
          destination_route: '/revision',
          action_label: 'Open Revision Queue',
        },
      ],
    });
    mockGetFeed.mockResolvedValue({
      range: '30d',
      window_label: 'last 30 days',
      items: [
        {
          insight_id: 'ins-1',
          kind: 'observed_trend',
          title: 'Objective quiz accuracy improved',
          description: 'Accuracy moved from 62% to 75%.',
          sample_size: 12,
          window_label: 'last 30 days',
        },
      ],
    });
  });

  it('renders overview, mastery, coverage, recommendations, and switches date range', async () => {
    renderInsightsPage();

    await waitFor(() => {
      expect(screen.getByText(/Evidence-Based Learning Analytics/i)).toBeInTheDocument();
    });

    expect(screen.getAllByText(/75% \(n=8\)/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Proficient: 8 objective questions answered/i)).toBeInTheDocument();
    expect(screen.getByText(/Review due flashcards/i)).toBeInTheDocument();
    expect(screen.getByText(/Objective quiz accuracy improved/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '7D' }));
    await waitFor(() => {
      expect(mockGetOverview).toHaveBeenCalledWith('7d', undefined);
    });
  });

  it('shows error alert when insights API fails', async () => {
    mockGetOverview.mockRejectedValueOnce(new Error('Network unavailable'));
    renderInsightsPage();

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Network unavailable/i);
    });
  });
});
