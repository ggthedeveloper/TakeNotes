import { apiRequest } from '@/services/apiClient';
import type { StudyCitation, StudyMaterialDetail } from '@/services/studyService';

export type ReviewRating = 'again' | 'hard' | 'good' | 'easy';
export type QueueFilter = 'due' | 'overdue' | 'new' | 'learning' | 'review' | 'all';
export type CalendarView = 'day' | 'week' | 'month';

export interface StudyPreferences {
  daily_review_limit: number;
  daily_new_limit: number;
  daily_study_target: number;
  preferred_study_days: string[];
  timezone: string;
  quiet_hours_start: string | null;
  quiet_hours_end: string | null;
  max_interval_days: number;
  show_streaks: boolean;
  reminders_enabled: boolean;
}

export interface ReviewQueueItem {
  flashcard_id: string;
  material_id: string;
  card_type: string;
  prompt: string;
  answer: string;
  explanation: string;
  topic: string | null;
  course_name: string | null;
  lecture_title: string | null;
  citations: StudyCitation[];
  learning_state: string;
  is_overdue: boolean;
  review_count: number;
  lapse_count: number;
  ease_factor: number;
  interval_days: number;
  next_review_at: string | null;
  last_reviewed_at: string | null;
}

export interface ReviewQueueResponse {
  items: ReviewQueueItem[];
  total: number;
  counts: {
    overdue: number;
    due_today: number;
    learning: number;
    new: number;
    total_cards: number;
    reviewed_today: number;
  };
}

export interface SubmitReviewResponse {
  state: {
    id: string;
    flashcard_id: string;
    learning_state: string;
    review_count: number;
    consecutive_correct: number;
    lapse_count: number;
    ease_factor: number;
    interval_days: number;
    last_rating: ReviewRating | null;
    last_reviewed_at: string | null;
    next_review_at: string | null;
  };
  log: {
    id: string;
    flashcard_id: string;
    rating: ReviewRating;
    new_state: string;
    new_interval_days: number;
    reviewed_at: string;
  };
  duplicate_prevented: boolean;
}

export interface WeakTopicItem {
  topic: string;
  course_name: string;
  observation_count: number;
  quiz_attempts: number;
  quiz_incorrect: number;
  quiz_skipped: number;
  flashcard_reviews: number;
  flashcard_again_hard: number;
  overdue_cards: number;
  difficult_cards: number;
  performance_score: number;
  is_weak: boolean;
  reasons: string[];
}

export interface CalendarDay {
  date: string;
  weekday: string;
  scheduled_reviews: number;
  overdue_reviews: number;
  completed_reviews: number;
  completed_sessions: number;
  daily_target: number;
  is_study_day: boolean;
  is_completed: boolean;
}

export interface RevisionCalendarResponse {
  view: CalendarView;
  timezone: string;
  start_date: string;
  end_date: string;
  days: CalendarDay[];
}

export interface RevisionDashboardResponse {
  due_today: number;
  overdue_cards: number;
  new_cards: number;
  learning_cards: number;
  review_cards: number;
  total_scheduled: number;
  reviews_completed_today: number;
  upcoming_7_days: number;
  course_load: Array<{
    course_name: string;
    total_cards: number;
    due_count: number;
    overdue_count: number;
    new_count: number;
  }>;
  weak_topics: WeakTopicItem[];
  recent_activity: Array<{
    id: string;
    flashcard_id: string;
    prompt: string;
    course_name: string | null;
    topic: string | null;
    rating: ReviewRating;
    new_state: string;
    new_interval_days: number;
    reviewed_at: string;
  }>;
  in_app_reminder: string | null;
  progress: {
    show_streaks: boolean;
    consecutive_active_days: number | null;
    total_completed_sessions: number;
    total_cards_reviewed: number;
    correct_recall_percent: number;
    daily_target: number;
    daily_target_completion_percent: number;
    metric_definitions: Record<string, string>;
  };
}

export const revisionService = {
  getDashboard(): Promise<RevisionDashboardResponse> {
    return apiRequest('/revision/dashboard');
  },

  getQueue(params: {
    queue_filter?: QueueFilter;
    course_name?: string;
    topic?: string;
    shuffle?: boolean;
  }): Promise<ReviewQueueResponse> {
    const qs = new URLSearchParams();
    if (params.queue_filter) qs.set('queue_filter', params.queue_filter);
    if (params.course_name) qs.set('course_name', params.course_name);
    if (params.topic) qs.set('topic', params.topic);
    if (params.shuffle) qs.set('shuffle', 'true');
    return apiRequest(`/revision/queue?${qs.toString()}`);
  },

  submitReview(payload: {
    flashcard_id: string;
    rating: ReviewRating;
    client_review_id?: string;
  }): Promise<SubmitReviewResponse> {
    return apiRequest('/revision/reviews', {
      method: 'POST',
      body: payload,
    });
  },

  getWeakTopics(
    windowDays = 30,
    minObservations = 3,
  ): Promise<{
    items: WeakTopicItem[];
    weak_count: number;
  }> {
    return apiRequest(
      `/revision/weak-topics?window_days=${windowDays}&min_observations=${minObservations}`,
    );
  },

  generateTargetedPractice(payload: {
    topic: string;
    mode: 'quiz' | 'flashcards';
    count?: number;
    allow_external_transmission?: boolean;
  }): Promise<StudyMaterialDetail> {
    return apiRequest('/revision/targeted-practice', {
      method: 'POST',
      body: payload,
    });
  },

  getCalendar(view: CalendarView = 'week', anchorDate?: string): Promise<RevisionCalendarResponse> {
    const qs = new URLSearchParams({ view });
    if (anchorDate) qs.set('anchor_date', anchorDate);
    return apiRequest(`/revision/calendar?${qs.toString()}`);
  },

  getPreferences(): Promise<StudyPreferences> {
    return apiRequest('/revision/preferences');
  },

  updatePreferences(payload: Partial<StudyPreferences>): Promise<StudyPreferences> {
    return apiRequest('/revision/preferences', {
      method: 'PATCH',
      body: payload,
    });
  },
};
