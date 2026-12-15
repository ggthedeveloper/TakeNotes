"""Authenticated Phase RAG-8 spaced repetition, weak topics, calendar, and preferences API."""

from __future__ import annotations

import json
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_secret_store
from app.api.v1.endpoints.study import _to_material_response
from app.core.config import Settings, get_settings
from app.db.models.revision import StudyPreference
from app.db.models.user import User
from app.db.session import get_db
from app.providers.secret_store import SecretStore
from app.schemas.revision import (
    CalendarViewSchema,
    QueueFilterSchema,
    ReviewLogListResponse,
    ReviewLogResponse,
    ReviewQueueResponse,
    ReviewStateResponse,
    RevisionCalendarResponse,
    RevisionDashboardResponse,
    StudyPreferenceResponse,
    StudyPreferenceUpdateRequest,
    SubmitReviewRequest,
    SubmitReviewResponse,
    TargetedPracticeRequest,
    WeakTopicListResponse,
    WeakTopicResponse,
)
from app.schemas.study import StudyMaterialResponse
from app.services.revision_service import RevisionService

router = APIRouter(prefix="/revision", tags=["Spaced Repetition & Revision"])


def _service(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> RevisionService:
    return RevisionService(db, settings=settings, secret_store=secret_store)


def _to_pref_response(pref: StudyPreference) -> StudyPreferenceResponse:
    try:
        days = json.loads(pref.preferred_study_days_json)
        if not isinstance(days, list):
            days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    except (json.JSONDecodeError, TypeError):
        days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    return StudyPreferenceResponse(
        daily_review_limit=pref.daily_review_limit,
        daily_new_limit=pref.daily_new_limit,
        daily_study_target=pref.daily_study_target,
        preferred_study_days=[str(d) for d in days],
        timezone=pref.timezone,
        quiet_hours_start=pref.quiet_hours_start,
        quiet_hours_end=pref.quiet_hours_end,
        max_interval_days=pref.max_interval_days,
        show_streaks=pref.show_streaks,
        reminders_enabled=pref.reminders_enabled,
    )


@router.get("/dashboard", response_model=RevisionDashboardResponse)
def get_revision_dashboard(
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> RevisionDashboardResponse:
    data = service.get_dashboard(current_user.id)
    return RevisionDashboardResponse.model_validate(data)


@router.get("/queue", response_model=ReviewQueueResponse)
def get_review_queue(
    queue_filter: QueueFilterSchema = Query(default="due"),
    material_id: UUID | None = Query(default=None),
    course_name: str | None = Query(default=None),
    lecture_title: str | None = Query(default=None),
    topic: str | None = Query(default=None),
    shuffle: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> ReviewQueueResponse:
    data = service.get_review_queue(
        current_user.id,
        queue_filter=queue_filter,
        material_id=material_id,
        course_name=course_name,
        lecture_title=lecture_title,
        topic=topic,
        shuffle=shuffle,
        limit=limit,
    )
    return ReviewQueueResponse.model_validate(data)


@router.post(
    "/reviews",
    response_model=SubmitReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_review(
    payload: SubmitReviewRequest,
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> SubmitReviewResponse:
    state, log, duplicate = service.submit_review(
        current_user.id,
        flashcard_id=payload.flashcard_id,
        rating=payload.rating,
        session_id=payload.session_id,
        client_review_id=payload.client_review_id,
    )
    return SubmitReviewResponse(
        state=ReviewStateResponse(
            id=state.id,
            flashcard_id=state.flashcard_id,
            learning_state=state.learning_state,
            review_count=state.review_count,
            consecutive_correct=state.consecutive_correct,
            lapse_count=state.lapse_count,
            ease_factor=state.ease_factor,
            interval_days=state.interval_days,
            last_rating=state.last_rating,
            last_reviewed_at=state.last_reviewed_at,
            next_review_at=state.next_review_at,
        ),
        log=ReviewLogResponse(
            id=log.id,
            flashcard_id=log.flashcard_id,
            session_id=log.session_id,
            rating=log.rating,
            previous_state=log.previous_state,
            new_state=log.new_state,
            previous_interval_days=log.previous_interval_days,
            new_interval_days=log.new_interval_days,
            previous_ease_factor=log.previous_ease_factor,
            new_ease_factor=log.new_ease_factor,
            reviewed_at=log.reviewed_at,
            scheduled_for_at=log.scheduled_for_at,
        ),
        duplicate_prevented=duplicate,
    )


@router.get("/logs", response_model=ReviewLogListResponse)
def list_review_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> ReviewLogListResponse:
    rows, total = service.list_review_logs(current_user.id, limit=limit, offset=offset)
    return ReviewLogListResponse(
        items=[
            ReviewLogResponse(
                id=lg.id,
                flashcard_id=lg.flashcard_id,
                session_id=lg.session_id,
                rating=lg.rating,
                previous_state=lg.previous_state,
                new_state=lg.new_state,
                previous_interval_days=lg.previous_interval_days,
                new_interval_days=lg.new_interval_days,
                previous_ease_factor=lg.previous_ease_factor,
                new_ease_factor=lg.new_ease_factor,
                reviewed_at=lg.reviewed_at,
                scheduled_for_at=lg.scheduled_for_at,
            )
            for lg in rows
        ],
        total=total,
    )


@router.get("/weak-topics", response_model=WeakTopicListResponse)
def get_weak_topics(
    window_days: int = Query(default=30, ge=1, le=365),
    min_observations: int = Query(default=3, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> WeakTopicListResponse:
    evals = service.get_weak_topics(
        current_user.id,
        window_days=window_days,
        min_observations=min_observations,
    )
    items = [WeakTopicResponse.model_validate(e.__dict__) for e in evals]
    return WeakTopicListResponse(
        items=items,
        weak_count=sum(1 for item in items if item.is_weak),
    )


@router.post(
    "/targeted-practice",
    response_model=StudyMaterialResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_targeted_practice(
    payload: TargetedPracticeRequest,
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> StudyMaterialResponse:
    mat = await service.generate_targeted_practice(
        current_user.id,
        topic=payload.topic,
        mode=payload.mode,
        count=payload.count,
        difficulty=payload.difficulty,
        language=payload.language,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
        provider=payload.provider,
        model=payload.model,
        allow_external_transmission=payload.allow_external_transmission,
    )
    return _to_material_response(mat)


@router.get("/calendar", response_model=RevisionCalendarResponse)
def get_revision_calendar(
    view: CalendarViewSchema = Query(default="week"),
    anchor_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> RevisionCalendarResponse:
    data = service.get_calendar(current_user.id, view=view, anchor_date=anchor_date)
    return RevisionCalendarResponse.model_validate(data)


@router.get("/preferences", response_model=StudyPreferenceResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> StudyPreferenceResponse:
    return _to_pref_response(service.get_preferences(current_user.id))


@router.patch("/preferences", response_model=StudyPreferenceResponse)
def update_preferences(
    payload: StudyPreferenceUpdateRequest,
    current_user: User = Depends(get_current_user),
    service: RevisionService = Depends(_service),
) -> StudyPreferenceResponse:
    pref = service.update_preferences(
        current_user.id,
        daily_review_limit=payload.daily_review_limit,
        daily_new_limit=payload.daily_new_limit,
        daily_study_target=payload.daily_study_target,
        preferred_study_days=payload.preferred_study_days,
        timezone_name=payload.timezone,
        quiet_hours_start=payload.quiet_hours_start,
        quiet_hours_end=payload.quiet_hours_end,
        max_interval_days=payload.max_interval_days,
        show_streaks=payload.show_streaks,
        reminders_enabled=payload.reminders_enabled,
    )
    return _to_pref_response(pref)
