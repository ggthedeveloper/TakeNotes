"""Authenticated Phase RAG-9 academic insights and learning analytics endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.insights import (
    AnalyticsRange,
    CourseAnalyticsListResponse,
    InsightsFeedResponse,
    InsightsOverviewResponse,
    InsightsTrendsResponse,
    LearningCoverageResponse,
    RecommendationsListResponse,
    TopicMasteryListResponse,
)
from app.services.insights_service import AcademicAnalyticsService

router = APIRouter(prefix="/insights", tags=["Academic Insights"])


def _service(db: Session = Depends(get_db)) -> AcademicAnalyticsService:
    return AcademicAnalyticsService(db)


@router.get("/overview", response_model=InsightsOverviewResponse)
def get_insights_overview(
    range: AnalyticsRange = Query(default="30d"),
    course_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> InsightsOverviewResponse:
    data = service.get_overview(current_user.id, range_key=range, course_id=course_id)
    return InsightsOverviewResponse.model_validate(data)


@router.get("/courses", response_model=CourseAnalyticsListResponse)
def get_insights_courses(
    range: AnalyticsRange = Query(default="30d"),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> CourseAnalyticsListResponse:
    data = service.get_courses(current_user.id, range_key=range)
    return CourseAnalyticsListResponse.model_validate(data)


@router.get("/trends", response_model=InsightsTrendsResponse)
def get_insights_trends(
    range: AnalyticsRange = Query(default="30d"),
    course_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> InsightsTrendsResponse:
    data = service.get_trends(current_user.id, range_key=range, course_id=course_id)
    return InsightsTrendsResponse.model_validate(data)


@router.get("/mastery", response_model=TopicMasteryListResponse)
def get_insights_mastery(
    range: AnalyticsRange = Query(default="30d"),
    course_id: UUID | None = Query(default=None),
    min_observations: int = Query(default=4, ge=1, le=50),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> TopicMasteryListResponse:
    data = service.get_mastery(
        current_user.id,
        range_key=range,
        course_id=course_id,
        min_observations=min_observations,
        limit=limit,
        offset=offset,
    )
    return TopicMasteryListResponse.model_validate(data)


@router.get("/coverage", response_model=LearningCoverageResponse)
def get_insights_coverage(
    range: AnalyticsRange = Query(default="30d"),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> LearningCoverageResponse:
    data = service.get_coverage(current_user.id, range_key=range)
    return LearningCoverageResponse.model_validate(data)


@router.get("/recommendations", response_model=RecommendationsListResponse)
def get_insights_recommendations(
    range: AnalyticsRange = Query(default="30d"),
    limit: int = Query(default=8, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> RecommendationsListResponse:
    data = service.get_recommendations(current_user.id, range_key=range, limit=limit)
    return RecommendationsListResponse.model_validate(data)


@router.get("/feed", response_model=InsightsFeedResponse)
def get_insights_feed(
    range: AnalyticsRange = Query(default="30d"),
    current_user: User = Depends(get_current_user),
    service: AcademicAnalyticsService = Depends(_service),
) -> InsightsFeedResponse:
    data = service.get_insights_feed(current_user.id, range_key=range)
    return InsightsFeedResponse.model_validate(data)
