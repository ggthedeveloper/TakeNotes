import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RevisionWorkspacePage } from '@/pages/RevisionWorkspacePage';
import { useAuthStore } from '@/stores/authStore';

const mockGetDashboard = vi.fn();
const mockGetQueue = vi.fn();
const mockSubmitReview = vi.fn();
const mockGetWeakTopics = vi.fn();
const mockGenerateTargetedPractice = vi.fn();
const mockGetCalendar = vi.fn();
const mockGetPreferences = vi.fn();
const mockUpdatePreferences = vi.fn();

vi.mock('@/services/revisionService', () => ({
  revisionService: {
    getDashboard: (...args: unknown[]) => mockGetDashboard(...args),
    getQueue: (...args: unknown[]) => mockGetQueue(...args),
    submitReview: (...args: unknown[]) => mockSubmitReview(...args),
    getWeakTopics: (...args: unknown[]) => mockGetWeakTopics(...args),
    generateTargetedPractice: (...args: unknown[]) => mockGenerateTargetedPractice(...args),
    getCalendar: (...args: unknown[]) => mockGetCalendar(...args),
    getPreferences: (...args: unknown[]) => mockGetPreferences(...args),
    updatePreferences: (...args: unknown[]) => mockUpdatePreferences(...args),
  },
}));

function renderRevisionPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/revision']}>
        <Routes>
          <Route path="/revision" element={<RevisionWorkspacePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('RevisionWorkspacePage (RAG-8)', () => {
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
    mockGetDashboard.mockResolvedValue({
      due_today: 2,
      overdue_cards: 1,
      new_cards: 3,
      learning_cards: 1,
      review_cards: 4,
      total_scheduled: 6,
      reviews_completed_today: 2,
      upcoming_7_days: 5,
      course_load: [
        {
          course_name: 'Linear Algebra',
          total_cards: 6,
          due_count: 2,
          overdue_count: 1,
          new_count: 3,
        },
      ],
      weak_topics: [],
      recent_activity: [],
      in_app_reminder: 'You have 1 overdue and 2 due flashcards today.',
      progress: {
        show_streaks: true,
        consecutive_active_days: 3,
        total_completed_sessions: 2,
        total_cards_reviewed: 10,
        correct_recall_percent: 80.0,
        daily_target: 20,
        daily_target_completion_percent: 10.0,
        metric_definitions: {
          correct_recall_percent: 'Percentage of logged flashcard reviews rated Good or Easy.',
        },
      },
    });
    mockGetQueue.mockResolvedValue({
      items: [
        {
          flashcard_id: 'fc-1',
          material_id: 'mat-1',
          card_type: 'qa',
          prompt: 'What satisfies Av = lambda v?',
          answer: 'An eigenvector v with eigenvalue lambda.',
          explanation: 'Standard definition.',
          topic: 'Eigenvalues',
          course_name: 'Linear Algebra',
          lecture_title: 'Eigenvalues Lecture',
          citations: [
            {
              citation_id: 'c1',
              lecture_title: 'Eigenvalues Lecture',
              timestamp_label: '00:15',
            },
          ],
          learning_state: 'new',
          is_overdue: false,
          review_count: 0,
          lapse_count: 0,
          ease_factor: 2.5,
          interval_days: 0,
          next_review_at: null,
          last_reviewed_at: null,
        },
      ],
      total: 1,
      counts: {
        overdue: 1,
        due_today: 2,
        learning: 1,
        new: 3,
        total_cards: 6,
        reviewed_today: 2,
      },
    });
    mockGetWeakTopics.mockResolvedValue({
      items: [
        {
          topic: 'Eigenvalues',
          course_name: 'Linear Algebra',
          observation_count: 4,
          quiz_attempts: 3,
          quiz_incorrect: 2,
          quiz_skipped: 0,
          flashcard_reviews: 1,
          flashcard_again_hard: 1,
          overdue_cards: 1,
          difficult_cards: 1,
          performance_score: 45.0,
          is_weak: true,
          reasons: ['You answered 2 of 3 quiz questions incorrectly.'],
        },
      ],
      weak_count: 1,
    });
    mockGetCalendar.mockResolvedValue({
      view: 'week',
      timezone: 'UTC',
      start_date: '2026-12-14',
      end_date: '2026-12-20',
      days: [
        {
          date: '2026-12-15',
          weekday: 'tue',
          scheduled_reviews: 3,
          overdue_reviews: 1,
          completed_reviews: 2,
          completed_sessions: 1,
          daily_target: 20,
          is_study_day: true,
          is_completed: false,
        },
      ],
    });
    mockGetPreferences.mockResolvedValue({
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
    });
  });

  it('renders dashboard reminder and completes a flashcard review rating', async () => {
    mockSubmitReview.mockResolvedValue({
      state: {
        id: 'st-1',
        flashcard_id: 'fc-1',
        learning_state: 'learning',
        review_count: 1,
        consecutive_correct: 1,
        lapse_count: 0,
        ease_factor: 2.5,
        interval_days: 1,
        last_rating: 'good',
        last_reviewed_at: '2026-12-15T00:00:00Z',
        next_review_at: '2026-12-16T00:00:00Z',
      },
      log: {
        id: 'lg-1',
        flashcard_id: 'fc-1',
        rating: 'good',
        new_state: 'learning',
        new_interval_days: 1,
        reviewed_at: '2026-12-15T00:00:00Z',
      },
      duplicate_prevented: false,
    });

    renderRevisionPage();

    await waitFor(() => {
      expect(
        screen.getByText(/You have 1 overdue and 2 due flashcards today\./i),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Review Flashcards/i }));
    expect(screen.getByText(/What satisfies Av = lambda v\?/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Reveal Answer/i }));
    expect(screen.getByText(/An eigenvector v with eigenvalue lambda\./i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /^Good$/i }));
    await waitFor(() => {
      expect(mockSubmitReview).toHaveBeenCalledWith({
        flashcard_id: 'fc-1',
        rating: 'good',
        client_review_id: 'fc-1:0:good',
      });
    });
  });

  it('triggers targeted practice from weak topics and saves preferences', async () => {
    mockGenerateTargetedPractice.mockResolvedValue({
      id: 'mat-tp-1',
      title: 'Targeted Practice: Eigenvalues',
      material_type: 'quiz',
    });
    mockUpdatePreferences.mockResolvedValue({
      daily_review_limit: 50,
      daily_new_limit: 20,
      daily_study_target: 20,
      preferred_study_days: ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'],
      timezone: 'UTC',
      quiet_hours_start: null,
      quiet_hours_end: null,
      max_interval_days: 365,
      show_streaks: false,
      reminders_enabled: true,
    });

    renderRevisionPage();

    await waitFor(() => {
      expect(screen.getByText(/Course Revision Load/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Weak Topics/i }));
    expect(
      screen.getByText(/You answered 2 of 3 quiz questions incorrectly\./i),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Practice Quiz/i }));
    await waitFor(() => {
      expect(mockGenerateTargetedPractice).toHaveBeenCalledWith({
        topic: 'Eigenvalues',
        mode: 'quiz',
        count: 5,
        allow_external_transmission: false,
      });
    });

    fireEvent.click(screen.getByRole('button', { name: /Calendar/i }));
    expect(screen.getByText(/Scheduled: 3/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Settings/i }));
    fireEvent.click(screen.getByRole('button', { name: /Save Preferences/i }));
    await waitFor(() => {
      expect(mockUpdatePreferences).toHaveBeenCalled();
    });
  });
});
