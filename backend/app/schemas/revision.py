"""Pydantic v2 request and response schemas for Phase RAG-8 spaced repetition & revision."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ReviewRatingSchema = Literal["again", "hard", "good", "easy"]
QueueFilterSchema = Literal["due", "overdue", "new", "learning", "review", "all"]
CalendarViewSchema = Literal["day", "week", "month"]
TargetedPracticeMode = Literal["quiz", "flashcards"]


class StudyPreferenceResponse(BaseModel):
    daily_review_limit: int
    daily_new_limit: int
    daily_study_target: int
    preferred_study_days: list[str]
    timezone: str
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    max_interval_days: int
    show_streaks: bool
    reminders_enabled: bool


class StudyPreferenceUpdateRequest(BaseModel):
    daily_review_limit: int | None = Field(default=None, ge=1, le=500)
    daily_new_limit: int | None = Field(default=None, ge=0, le=200)
    daily_study_target: int | None = Field(default=None, ge=1, le=500)
    preferred_study_days: list[str] | None = None
    timezone: str | None = Field(default=None, max_length=64)
    quiet_hours_start: str | None = Field(default=None, max_length=8)
    quiet_hours_end: str | None = Field(default=None, max_length=8)
    max_interval_days: int | None = Field(default=None, ge=7, le=3650)
    show_streaks: bool | None = None
    reminders_enabled: bool | None = None


class ReviewQueueItemResponse(BaseModel):
    flashcard_id: UUID
    material_id: UUID
    card_type: str
    prompt: str
    answer: str
    explanation: str
    topic: str | None = None
    course_name: str | None = None
    lecture_title: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    learning_state: str
    is_overdue: bool
    review_count: int
    lapse_count: int
    ease_factor: float
    interval_days: float
    next_review_at: datetime | None = None
    last_reviewed_at: datetime | None = None


class ReviewQueueCountsResponse(BaseModel):
    overdue: int
    due_today: int
    learning: int
    new: int
    total_cards: int
    reviewed_today: int


class ReviewQueueResponse(BaseModel):
    items: list[ReviewQueueItemResponse]
    total: int
    counts: ReviewQueueCountsResponse


class SubmitReviewRequest(BaseModel):
    flashcard_id: UUID
    rating: ReviewRatingSchema
    session_id: UUID | None = None
    client_review_id: str | None = Field(default=None, max_length=128)


class ReviewStateResponse(BaseModel):
    id: UUID
    flashcard_id: UUID
    learning_state: str
    review_count: int
    consecutive_correct: int
    lapse_count: int
    ease_factor: float
    interval_days: float
    last_rating: str | None = None
    last_reviewed_at: datetime | None = None
    next_review_at: datetime | None = None


class ReviewLogResponse(BaseModel):
    id: UUID
    flashcard_id: UUID
    session_id: UUID | None = None
    rating: str
    previous_state: str
    new_state: str
    previous_interval_days: float
    new_interval_days: float
    previous_ease_factor: float
    new_ease_factor: float
    reviewed_at: datetime
    scheduled_for_at: datetime | None = None


class SubmitReviewResponse(BaseModel):
    state: ReviewStateResponse
    log: ReviewLogResponse
    duplicate_prevented: bool = False


class ReviewLogListResponse(BaseModel):
    items: list[ReviewLogResponse]
    total: int


class WeakTopicResponse(BaseModel):
    topic: str
    course_name: str
    observation_count: int
    quiz_attempts: int
    quiz_incorrect: int
    quiz_skipped: int
    flashcard_reviews: int
    flashcard_again_hard: int
    overdue_cards: int
    difficult_cards: int
    performance_score: float
    is_weak: bool
    reasons: list[str] = Field(default_factory=list)


class WeakTopicListResponse(BaseModel):
    items: list[WeakTopicResponse]
    weak_count: int


class TargetedPracticeRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    mode: TargetedPracticeMode = "quiz"
    count: int = Field(default=5, ge=1, le=20)
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "mixed"
    language: str = Field(default="en", max_length=32)
    course_ids: list[UUID] = Field(default_factory=list)
    lecture_ids: list[UUID] = Field(default_factory=list)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=128)
    allow_external_transmission: bool = False


class CalendarDayResponse(BaseModel):
    date: date
    weekday: str
    scheduled_reviews: int
    overdue_reviews: int
    completed_reviews: int
    completed_sessions: int
    daily_target: int
    is_study_day: bool
    is_completed: bool


class RevisionCalendarResponse(BaseModel):
    view: CalendarViewSchema
    timezone: str
    start_date: date
    end_date: date
    days: list[CalendarDayResponse]


class CourseLoadItemResponse(BaseModel):
    course_name: str
    total_cards: int
    due_count: int
    overdue_count: int
    new_count: int


class RecentReviewActivityResponse(BaseModel):
    id: UUID
    flashcard_id: UUID
    prompt: str
    course_name: str | None = None
    topic: str | None = None
    rating: str
    new_state: str
    new_interval_days: float
    reviewed_at: datetime


class RevisionProgressResponse(BaseModel):
    show_streaks: bool
    consecutive_active_days: int | None = None
    total_completed_sessions: int
    total_cards_reviewed: int
    correct_recall_percent: float
    daily_target: int
    daily_target_completion_percent: float
    metric_definitions: dict[str, str]


class RevisionDashboardResponse(BaseModel):
    due_today: int
    overdue_cards: int
    new_cards: int
    learning_cards: int
    review_cards: int
    total_scheduled: int
    reviews_completed_today: int
    upcoming_7_days: int
    course_load: list[CourseLoadItemResponse]
    weak_topics: list[WeakTopicResponse]
    recent_activity: list[RecentReviewActivityResponse]
    in_app_reminder: str | None = None
    progress: RevisionProgressResponse
