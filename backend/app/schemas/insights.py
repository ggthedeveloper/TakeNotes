"""Pydantic v2 response schemas for Phase RAG-9 academic insights & learning analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AnalyticsRange = Literal["7d", "30d", "90d", "all"]


class ObservedFactsResponse(BaseModel):
    total_courses: int
    courses_with_activity: int
    total_lectures: int
    indexed_sources: int
    total_study_sessions: int
    total_quizzes_attempted: int
    total_quiz_questions_answered: int
    total_flashcard_reviews: int
    active_study_days: int


class DerivedMetricsResponse(BaseModel):
    objective_quiz_accuracy_percent: float | None = None
    objective_sample_size: int


class CourseAnalyticsItemResponse(BaseModel):
    course_id: str
    course_name: str
    lectures_total: int
    lectures_indexed: int
    study_sessions_count: int
    objective_questions_answered: int
    objective_accuracy_percent: float | None = None
    flashcard_reviews_count: int
    total_observations: int
    coverage_status: str


class RecentActivityItemResponse(BaseModel):
    source_kind: str
    course_name: str
    topic: str
    is_correct: bool | None = None
    score: float
    observed_at: datetime


class InsightsOverviewResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    observed_facts: ObservedFactsResponse
    derived_metrics: DerivedMetricsResponse
    course_breakdown: list[CourseAnalyticsItemResponse] = Field(default_factory=list)
    recent_activity: list[RecentActivityItemResponse] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class CourseAnalyticsListResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    items: list[CourseAnalyticsItemResponse] = Field(default_factory=list)


class TrendPointResponse(BaseModel):
    date: str
    quiz_questions_attempted: int
    objective_accuracy_percent: float | None = None
    flashcard_reviews: int
    sessions_completed: int


class InsightsTrendsResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    timezone: str
    points: list[TrendPointResponse] = Field(default_factory=list)


class TopicMasteryItemResponse(BaseModel):
    topic: str
    course_id: str | None = None
    course_name: str
    mastery_level: str
    observation_count: int
    objective_attempts: int
    objective_correct: int
    objective_accuracy_percent: float | None = None
    flashcard_reviews: int
    distinct_sessions: int
    weighted_score: float | None = None
    recent_trend: str
    last_observed_at: datetime | None = None
    explanation: str
    is_derived_indicator: bool = True


class TopicMasteryListResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    min_observations: int
    total: int
    items: list[TopicMasteryItemResponse] = Field(default_factory=list)


class CourseCoverageResponse(BaseModel):
    course_id: str
    course_name: str
    total_lectures: int
    indexed_lectures: int
    studied_lectures: int
    unstudied_lectures: list[str] = Field(default_factory=list)
    study_sessions_count: int
    flashcard_reviews_count: int
    coverage_status: str
    note: str


class TopicGapResponse(BaseModel):
    topic: str
    course_name: str
    gap_type: str
    observation_count: int
    detail: str


class LearningCoverageResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    courses: list[CourseCoverageResponse] = Field(default_factory=list)
    topic_gaps: list[TopicGapResponse] = Field(default_factory=list)
    limitation_note: str


class RecommendationItemResponse(BaseModel):
    recommendation_id: str
    category: str
    title: str
    reason: str
    priority_score: float
    course_name: str | None = None
    topic: str | None = None
    lecture_title: str | None = None
    destination_route: str
    action_label: str


class RecommendationsListResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    items: list[RecommendationItemResponse] = Field(default_factory=list)


class LearningInsightItemResponse(BaseModel):
    insight_id: str
    kind: str
    title: str
    description: str
    sample_size: int
    window_label: str


class InsightsFeedResponse(BaseModel):
    range: AnalyticsRange
    window_label: str
    items: list[LearningInsightItemResponse] = Field(default_factory=list)
