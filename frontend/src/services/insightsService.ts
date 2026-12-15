import { apiRequest } from '@/services/apiClient';

export type AnalyticsRange = '7d' | '30d' | '90d' | 'all';

export interface InsightsOverviewResponse {
  range: AnalyticsRange;
  window_label: string;
  observed_facts: {
    total_courses: number;
    courses_with_activity: number;
    total_lectures: number;
    indexed_sources: number;
    total_study_sessions: number;
    total_quizzes_attempted: number;
    total_quiz_questions_answered: number;
    total_flashcard_reviews: number;
    active_study_days: number;
  };
  derived_metrics: {
    objective_quiz_accuracy_percent: number | null;
    objective_sample_size: number;
  };
  course_breakdown: CourseAnalyticsItem[];
  recent_activity: Array<{
    source_kind: string;
    course_name: string;
    topic: string;
    is_correct: boolean | null;
    score: number;
    observed_at: string;
  }>;
  limitations: string[];
}

export interface CourseAnalyticsItem {
  course_id: string;
  course_name: string;
  lectures_total: number;
  lectures_indexed: number;
  study_sessions_count: number;
  objective_questions_answered: number;
  objective_accuracy_percent: number | null;
  flashcard_reviews_count: number;
  total_observations: number;
  coverage_status: string;
}

export interface TrendPoint {
  date: string;
  quiz_questions_attempted: number;
  objective_accuracy_percent: number | null;
  flashcard_reviews: number;
  sessions_completed: number;
}

export interface InsightsTrendsResponse {
  range: AnalyticsRange;
  window_label: string;
  timezone: string;
  points: TrendPoint[];
}

export interface TopicMasteryItem {
  topic: string;
  course_id: string | null;
  course_name: string;
  mastery_level:
    'insufficient_evidence' | 'emerging' | 'developing' | 'proficient' | 'strong_evidence';
  observation_count: number;
  objective_attempts: number;
  objective_correct: number;
  objective_accuracy_percent: number | null;
  flashcard_reviews: number;
  distinct_sessions: number;
  weighted_score: number | null;
  recent_trend: string;
  last_observed_at: string | null;
  explanation: string;
  is_derived_indicator: boolean;
}

export interface LearningCoverageResponse {
  range: AnalyticsRange;
  window_label: string;
  courses: Array<{
    course_id: string;
    course_name: string;
    total_lectures: number;
    indexed_lectures: number;
    studied_lectures: number;
    unstudied_lectures: string[];
    study_sessions_count: number;
    flashcard_reviews_count: number;
    coverage_status: string;
    note: string;
  }>;
  topic_gaps: Array<{
    topic: string;
    course_name: string;
    gap_type: string;
    observation_count: number;
    detail: string;
  }>;
  limitation_note: string;
}

export interface RecommendationItem {
  recommendation_id: string;
  category: string;
  title: string;
  reason: string;
  priority_score: number;
  course_name: string | null;
  topic: string | null;
  lecture_title: string | null;
  destination_route: string;
  action_label: string;
}

export interface LearningInsightItem {
  insight_id: string;
  kind: string;
  title: string;
  description: string;
  sample_size: number;
  window_label: string;
}

export const insightsService = {
  getOverview(range: AnalyticsRange = '30d', courseId?: string): Promise<InsightsOverviewResponse> {
    const qs = new URLSearchParams({ range });
    if (courseId) qs.set('course_id', courseId);
    return apiRequest(`/insights/overview?${qs.toString()}`);
  },

  getTrends(range: AnalyticsRange = '30d', courseId?: string): Promise<InsightsTrendsResponse> {
    const qs = new URLSearchParams({ range });
    if (courseId) qs.set('course_id', courseId);
    return apiRequest(`/insights/trends?${qs.toString()}`);
  },

  getMastery(
    range: AnalyticsRange = '30d',
    courseId?: string,
  ): Promise<{
    range: AnalyticsRange;
    window_label: string;
    min_observations: number;
    total: number;
    items: TopicMasteryItem[];
  }> {
    const qs = new URLSearchParams({ range });
    if (courseId) qs.set('course_id', courseId);
    return apiRequest(`/insights/mastery?${qs.toString()}`);
  },

  getCoverage(range: AnalyticsRange = '30d'): Promise<LearningCoverageResponse> {
    return apiRequest(`/insights/coverage?range=${range}`);
  },

  getRecommendations(range: AnalyticsRange = '30d'): Promise<{
    range: AnalyticsRange;
    window_label: string;
    items: RecommendationItem[];
  }> {
    return apiRequest(`/insights/recommendations?range=${range}`);
  },

  getFeed(range: AnalyticsRange = '30d'): Promise<{
    range: AnalyticsRange;
    window_label: string;
    items: LearningInsightItem[];
  }> {
    return apiRequest(`/insights/feed?range=${range}`);
  },
};
