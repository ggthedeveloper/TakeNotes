"""SQL-backed academic analytics, mastery, coverage, and recommendation service (RAG-9)."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models.lecture import Lecture
from app.db.models.project import Project
from app.db.models.rag import KnowledgeChunk
from app.db.models.revision import FlashcardReviewLog, FlashcardReviewState, StudyPreference
from app.db.models.source import Source
from app.db.models.study import (
    StudyFlashcard,
    StudyMaterial,
    StudyQuizQuestion,
    StudySession,
    StudySessionResponse,
)
from app.rag.analytics import (
    CourseCoverageSummary,
    LearningCoverageAnalyzer,
    LearningInsightGenerator,
    LearningRecommendationEngine,
    TopicActivityRecord,
    TopicMasteryAnalyzer,
    TopicMasteryAssessment,
)
from app.rag.spaced_repetition import as_utc, local_day_bounds, resolve_timezone

_OBJECTIVE_TYPES = {"mcq", "multi_select", "true_false", "fill_blank"}


def _json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return default


def _window_bounds(
    range_key: str, now_utc: datetime
) -> tuple[datetime | None, datetime | None, str]:
    if range_key == "7d":
        return now_utc - timedelta(days=7), now_utc - timedelta(days=14), "last 7 days"
    if range_key == "90d":
        return now_utc - timedelta(days=90), now_utc - timedelta(days=180), "last 90 days"
    if range_key == "all":
        return None, None, "all available history"
    return now_utc - timedelta(days=30), now_utc - timedelta(days=60), "last 30 days"


class AcademicAnalyticsService:
    """Computes user-scoped, evidence-grounded learning analytics from stored SQLite records."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.mastery_analyzer = TopicMasteryAnalyzer()
        self.coverage_analyzer = LearningCoverageAnalyzer()
        self.recommendation_engine = LearningRecommendationEngine()
        self.insight_generator = LearningInsightGenerator()

    def _get_timezone(self, user_id: uuid.UUID) -> tuple[str, StudyPreference | None]:
        pref = self.db.scalar(
            select(StudyPreference).where(StudyPreference.user_id == user_id)
        )
        return (pref.timezone if pref else "UTC"), pref

    def _load_user_courses(
        self, user_id: uuid.UUID, course_id: uuid.UUID | None = None
    ) -> list[Project]:
        stmt = select(Project).where(Project.user_id == user_id).order_by(Project.created_at)
        if course_id is not None:
            stmt = stmt.where(Project.id == course_id)
        courses = list(self.db.scalars(stmt))
        if course_id is not None and not courses:
            raise NotFoundError("Course not found.")
        return courses

    def _collect_topic_records(
        self,
        user_id: uuid.UUID,
        *,
        since_utc: datetime | None,
        course_name_filter: str | None = None,
        course_id_by_name: dict[str, str] | None = None,
    ) -> list[TopicActivityRecord]:
        id_map = course_id_by_name or {}
        records: list[TopicActivityRecord] = []

        # Quiz responses
        q_stmt = (
            select(StudySessionResponse, StudyQuizQuestion, StudyMaterial)
            .join(StudyQuizQuestion, StudySessionResponse.question_id == StudyQuizQuestion.id)
            .join(StudyMaterial, StudyQuizQuestion.material_id == StudyMaterial.id)
            .where(StudySessionResponse.user_id == user_id)
        )
        if since_utc is not None:
            q_stmt = q_stmt.where(StudySessionResponse.created_at >= since_utc)

        for resp, q, mat in self.db.execute(q_stmt).all():
            c_name = "General"
            c_id: str | None = None
            cits = _json_loads(q.citations_json, [])
            if isinstance(cits, list) and cits and isinstance(cits[0], dict):
                c_name = str(cits[0].get("course_name") or "General")
                raw_cid = cits[0].get("course_id")
                c_id = str(raw_cid) if raw_cid else id_map.get(c_name)
            else:
                c_id = id_map.get(c_name)
            if course_name_filter and c_name != course_name_filter:
                continue
            t_name = q.topic or mat.topic or "General"
            records.append(
                TopicActivityRecord(
                    topic=t_name,
                    course_id=c_id,
                    course_name=c_name,
                    source_kind="quiz",
                    is_objective=q.question_type in _OBJECTIVE_TYPES,
                    is_correct=resp.is_correct,
                    is_skipped=resp.is_skipped,
                    score=float(resp.score),
                    session_id=str(resp.session_id),
                    observed_at=as_utc(resp.created_at),
                )
            )

        # Flashcard review logs
        c_stmt = (
            select(FlashcardReviewLog, StudyFlashcard)
            .join(StudyFlashcard, FlashcardReviewLog.flashcard_id == StudyFlashcard.id)
            .where(FlashcardReviewLog.user_id == user_id)
        )
        if since_utc is not None:
            c_stmt = c_stmt.where(FlashcardReviewLog.reviewed_at >= since_utc)

        rating_scores = {"again": 0.0, "hard": 0.45, "good": 0.85, "easy": 1.0}
        for log, card in self.db.execute(c_stmt).all():
            c_name = card.course_name or "General"
            if course_name_filter and c_name != course_name_filter:
                continue
            records.append(
                TopicActivityRecord(
                    topic=card.topic or "General",
                    course_id=id_map.get(c_name),
                    course_name=c_name,
                    source_kind="flashcard",
                    is_objective=False,
                    is_correct=log.rating in ("good", "easy"),
                    is_skipped=False,
                    score=rating_scores.get(log.rating, 0.7),
                    session_id=str(log.session_id) if log.session_id else None,
                    observed_at=as_utc(log.reviewed_at),
                )
            )

        return records

    def _build_course_metrics(
        self,
        user_id: uuid.UUID,
        *,
        since_utc: datetime | None,
        course_id: uuid.UUID | None = None,
    ) -> tuple[list[dict[str, Any]], list[CourseCoverageSummary]]:
        courses = self._load_user_courses(user_id, course_id=course_id)
        if not courses:
            return [], []

        course_ids = [c.id for c in courses]

        # SQL aggregation: lectures per project
        lec_rows = self.db.execute(
            select(Source.project_id, Lecture.id, Lecture.title)
            .join(Source, Lecture.source_id == Source.id)
            .where(Source.user_id == user_id, Source.project_id.in_(course_ids))
        ).all()
        lectures_by_course: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = defaultdict(list)
        for pid, lid, ltitle in lec_rows:
            lectures_by_course[pid].append((lid, ltitle))

        # SQL aggregation: indexed lectures per project
        idx_rows = self.db.execute(
            select(KnowledgeChunk.project_id, func.count(func.distinct(KnowledgeChunk.lecture_id)))
            .where(
                KnowledgeChunk.user_id == user_id,
                KnowledgeChunk.project_id.in_(course_ids),
            )
            .group_by(KnowledgeChunk.project_id)
        ).all()
        indexed_by_course = {cid: int(cnt) for cid, cnt in idx_rows if cid is not None}

        # Topic records grouped by course_name
        id_by_name = {c.title: str(c.id) for c in courses}
        records = self._collect_topic_records(
            user_id, since_utc=since_utc, course_id_by_name=id_by_name
        )
        recs_by_course: dict[str, list[TopicActivityRecord]] = defaultdict(list)
        for r in records:
            recs_by_course[r.course_name].append(r)

        # Study sessions with interaction (attempted_count > 0 or completed)
        sess_stmt = select(StudySession).where(
            StudySession.user_id == user_id,
            (StudySession.attempted_count > 0) | (StudySession.status == "completed"),
        )
        if since_utc is not None:
            sess_stmt = sess_stmt.where(StudySession.started_at >= since_utc)
        sessions = list(self.db.scalars(sess_stmt))
        mat_ids = {s.material_id for s in sessions}
        mat_map: dict[uuid.UUID, StudyMaterial] = {}
        if mat_ids:
            for m in self.db.scalars(select(StudyMaterial).where(StudyMaterial.id.in_(mat_ids))):
                mat_map[m.id] = m

        sessions_by_course_id: dict[str, int] = defaultdict(int)
        for s in sessions:
            m = mat_map.get(s.material_id)
            if not m:
                continue
            cids = _json_loads(m.course_ids_json, [])
            if isinstance(cids, list):
                for cid in cids:
                    sessions_by_course_id[str(cid)] += 1

        course_analytics: list[dict[str, Any]] = []
        coverages: list[CourseCoverageSummary] = []

        for c in courses:
            c_lecs = lectures_by_course.get(c.id, [])
            total_lecs = len(c_lecs)
            indexed_lecs = indexed_by_course.get(c.id, 0)
            c_recs = recs_by_course.get(c.title, [])
            obj_recs = [
                r
                for r in c_recs
                if r.source_kind == "quiz" and r.is_objective and not r.is_skipped
            ]
            obj_attempts = len(obj_recs)
            obj_correct = sum(1 for r in obj_recs if r.is_correct is True)
            obj_acc = round((obj_correct / obj_attempts) * 100.0, 1) if obj_attempts > 0 else None
            fc_reviews = sum(1 for r in c_recs if r.source_kind == "flashcard")
            sess_cnt = sessions_by_course_id.get(str(c.id), 0)
            has_activity = (obj_attempts + fc_reviews + sess_cnt) > 0

            studied_lecs = min(total_lecs, 1 if has_activity and total_lecs > 0 else 0)
            unstudied = [title for _, title in c_lecs] if not has_activity else []
            cov_status = (
                "no_activity"
                if not has_activity
                else "active"
                if (obj_attempts + fc_reviews) >= 3
                else "partial_activity"
            )

            course_analytics.append(
                {
                    "course_id": str(c.id),
                    "course_name": c.title,
                    "lectures_total": total_lecs,
                    "lectures_indexed": indexed_lecs,
                    "study_sessions_count": sess_cnt,
                    "objective_questions_answered": obj_attempts,
                    "objective_accuracy_percent": obj_acc,
                    "flashcard_reviews_count": fc_reviews,
                    "total_observations": len(c_recs),
                    "coverage_status": cov_status,
                }
            )
            coverages.append(
                CourseCoverageSummary(
                    course_id=str(c.id),
                    course_name=c.title,
                    total_lectures=total_lecs,
                    indexed_lectures=indexed_lecs,
                    studied_lectures=studied_lecs,
                    unstudied_lectures=unstudied[:10],
                    study_sessions_count=sess_cnt,
                    flashcard_reviews_count=fc_reviews,
                    coverage_status=cov_status,
                    note=(
                        "No recorded study sessions or flashcard reviews yet "
                        "(lack of activity does not imply poor understanding)."
                        if not has_activity
                        else f"{len(c_recs)} recorded study/review observation(s)."
                    ),
                )
            )

        return course_analytics, coverages

    def get_overview(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        course_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, _, window_label = _window_bounds(range_key, now_utc)
        courses = self._load_user_courses(user_id, course_id=course_id)
        course_ids = [c.id for c in courses]

        total_lectures = 0
        indexed_sources = 0
        if course_ids:
            total_lectures = int(
                self.db.scalar(
                    select(func.count(Lecture.id))
                    .join(Source, Lecture.source_id == Source.id)
                    .where(Source.user_id == user_id, Source.project_id.in_(course_ids))
                )
                or 0
            )
            indexed_sources = int(
                self.db.scalar(
                    select(func.count(func.distinct(KnowledgeChunk.source_id))).where(
                        KnowledgeChunk.user_id == user_id,
                        KnowledgeChunk.project_id.in_(course_ids),
                    )
                )
                or 0
            )

        # Only count sessions where user interacted (attempted_count > 0 or completed)
        sess_stmt = select(func.count(StudySession.id)).where(
            StudySession.user_id == user_id,
            (StudySession.attempted_count > 0) | (StudySession.status == "completed"),
        )
        if since_utc is not None:
            sess_stmt = sess_stmt.where(StudySession.started_at >= since_utc)
        total_study_sessions = int(self.db.scalar(sess_stmt) or 0)

        quiz_sess_stmt = select(func.count(StudySession.id)).where(
            StudySession.user_id == user_id,
            StudySession.session_type == "quiz",
            (StudySession.attempted_count > 0) | (StudySession.status == "completed"),
        )
        if since_utc is not None:
            quiz_sess_stmt = quiz_sess_stmt.where(StudySession.started_at >= since_utc)
        total_quizzes_attempted = int(self.db.scalar(quiz_sess_stmt) or 0)

        id_by_name = {c.title: str(c.id) for c in courses}
        course_filter_name = courses[0].title if (course_id is not None and courses) else None
        records = self._collect_topic_records(
            user_id,
            since_utc=since_utc,
            course_name_filter=course_filter_name,
            course_id_by_name=id_by_name,
        )

        quiz_answered = sum(1 for r in records if r.source_kind == "quiz" and not r.is_skipped)
        obj_answered = [
            r for r in records if r.source_kind == "quiz" and r.is_objective and not r.is_skipped
        ]
        obj_correct = sum(1 for r in obj_answered if r.is_correct is True)
        obj_accuracy = (
            round((obj_correct / len(obj_answered)) * 100.0, 1) if obj_answered else None
        )
        fc_reviews = sum(1 for r in records if r.source_kind == "flashcard")

        course_analytics, _ = self._build_course_metrics(
            user_id, since_utc=since_utc, course_id=course_id
        )
        courses_with_activity = sum(
            1 for ca in course_analytics if ca["coverage_status"] != "no_activity"
        )

        tz_name, _ = self._get_timezone(user_id)
        tz = resolve_timezone(tz_name)
        active_days = len({r.observed_at.astimezone(tz).date() for r in records})

        recent = sorted(records, key=lambda r: r.observed_at, reverse=True)[:10]
        recent_activity = [
            {
                "source_kind": r.source_kind,
                "course_name": r.course_name,
                "topic": r.topic,
                "is_correct": r.is_correct,
                "score": r.score,
                "observed_at": r.observed_at,
            }
            for r in recent
        ]

        return {
            "range": range_key,
            "window_label": window_label,
            "observed_facts": {
                "total_courses": len(courses),
                "courses_with_activity": courses_with_activity,
                "total_lectures": total_lectures,
                "indexed_sources": indexed_sources,
                "total_study_sessions": total_study_sessions,
                "total_quizzes_attempted": total_quizzes_attempted,
                "total_quiz_questions_answered": quiz_answered,
                "total_flashcard_reviews": fc_reviews,
                "active_study_days": active_days,
            },
            "derived_metrics": {
                "objective_quiz_accuracy_percent": obj_accuracy,
                "objective_sample_size": len(obj_answered),
            },
            "course_breakdown": course_analytics,
            "recent_activity": recent_activity,
            "limitations": [
                (
                    "Generated summaries, flashcards, and quizzes are not counted as "
                    "completed study activity until interacted with."
                ),
                (
                    "Objective accuracy reflects recorded quiz answers only and is not "
                    "a scientific measure of long-term retention."
                ),
            ],
        }

    def get_courses(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, _, window_label = _window_bounds(range_key, now_utc)
        course_analytics, _ = self._build_course_metrics(user_id, since_utc=since_utc)
        return {
            "range": range_key,
            "window_label": window_label,
            "items": course_analytics,
        }

    def get_trends(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        course_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, _, window_label = _window_bounds(range_key, now_utc)
        tz_name, _ = self._get_timezone(user_id)
        tz = resolve_timezone(tz_name)
        courses = self._load_user_courses(user_id, course_id=course_id)
        course_filter_name = courses[0].title if (course_id is not None and courses) else None
        id_by_name = {c.title: str(c.id) for c in courses}

        records = self._collect_topic_records(
            user_id,
            since_utc=since_utc,
            course_name_filter=course_filter_name,
            course_id_by_name=id_by_name,
        )

        sess_stmt = select(StudySession).where(
            StudySession.user_id == user_id,
            (StudySession.attempted_count > 0) | (StudySession.status == "completed"),
        )
        if since_utc is not None:
            sess_stmt = sess_stmt.where(StudySession.started_at >= since_utc)
        sessions = list(self.db.scalars(sess_stmt))

        buckets: dict[date, dict[str, Any]] = defaultdict(
            lambda: {
                "quiz_attempted": 0,
                "obj_attempted": 0,
                "obj_correct": 0,
                "flashcard_reviews": 0,
                "sessions_completed": 0,
            }
        )
        for r in records:
            d = r.observed_at.astimezone(tz).date()
            if r.source_kind == "quiz" and not r.is_skipped:
                buckets[d]["quiz_attempted"] += 1
                if r.is_objective:
                    buckets[d]["obj_attempted"] += 1
                    if r.is_correct is True:
                        buckets[d]["obj_correct"] += 1
            elif r.source_kind == "flashcard":
                buckets[d]["flashcard_reviews"] += 1

        for s in sessions:
            dt = s.ended_at or s.started_at
            d = as_utc(dt).astimezone(tz).date()
            buckets[d]["sessions_completed"] += 1

        points = []
        for d in sorted(buckets.keys()):
            b = buckets[d]
            acc = (
                round((b["obj_correct"] / b["obj_attempted"]) * 100.0, 1)
                if b["obj_attempted"] > 0
                else None
            )
            points.append(
                {
                    "date": d.isoformat(),
                    "quiz_questions_attempted": b["quiz_attempted"],
                    "objective_accuracy_percent": acc,
                    "flashcard_reviews": b["flashcard_reviews"],
                    "sessions_completed": b["sessions_completed"],
                }
            )

        return {
            "range": range_key,
            "window_label": window_label,
            "timezone": tz_name,
            "points": points,
        }

    def get_mastery(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        course_id: uuid.UUID | None = None,
        min_observations: int = 4,
        limit: int = 50,
        offset: int = 0,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, _, window_label = _window_bounds(range_key, now_utc)
        courses = self._load_user_courses(user_id, course_id=course_id)
        course_filter_name = courses[0].title if (course_id is not None and courses) else None
        id_by_name = {c.title: str(c.id) for c in courses}

        records = self._collect_topic_records(
            user_id,
            since_utc=since_utc,
            course_name_filter=course_filter_name,
            course_id_by_name=id_by_name,
        )
        assessments = self.mastery_analyzer.assess(records, min_observations=min_observations)
        total = len(assessments)
        paged = assessments[offset : offset + limit]
        return {
            "range": range_key,
            "window_label": window_label,
            "min_observations": min_observations,
            "total": total,
            "items": [a.__dict__ for a in paged],
        }

    def get_coverage(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, _, window_label = _window_bounds(range_key, now_utc)
        courses = self._load_user_courses(user_id)
        id_by_name = {c.title: str(c.id) for c in courses}
        records = self._collect_topic_records(
            user_id, since_utc=since_utc, course_id_by_name=id_by_name
        )
        assessments: list[TopicMasteryAssessment] = self.mastery_analyzer.assess(records)
        _, coverages = self._build_course_metrics(user_id, since_utc=since_utc)
        gaps = self.coverage_analyzer.analyze_gaps(assessments=assessments, now=now_utc)
        return {
            "range": range_key,
            "window_label": window_label,
            "courses": [c.__dict__ for c in coverages],
            "topic_gaps": [g.__dict__ for g in gaps],
            "limitation_note": (
                "Coverage is derived from recorded TakeNotes study activity only. "
                "Unstudied courses or topics are not inferred as poor understanding, "
                "and external syllabus completeness is not claimed."
            ),
        }

    def get_recommendations(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        limit: int = 8,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, _, window_label = _window_bounds(range_key, now_utc)
        tz_name, pref = self._get_timezone(user_id)
        start_utc, end_utc, _ = local_day_bounds(now_utc, tz_name)

        daily_limit = pref.daily_review_limit if pref else 50
        reviewed_today = int(
            self.db.scalar(
                select(func.count(FlashcardReviewLog.id)).where(
                    FlashcardReviewLog.user_id == user_id,
                    FlashcardReviewLog.reviewed_at >= start_utc,
                    FlashcardReviewLog.reviewed_at < end_utc,
                )
            )
            or 0
        )

        # Due & overdue counts via indexed query
        due_states = list(
            self.db.scalars(
                select(FlashcardReviewState).where(
                    FlashcardReviewState.user_id == user_id,
                    FlashcardReviewState.next_review_at.is_not(None),
                    FlashcardReviewState.next_review_at < end_utc,
                )
            )
        )
        overdue_cnt = sum(1 for st in due_states if as_utc(st.next_review_at) < start_utc)
        due_cnt = len(due_states) - overdue_cnt

        courses = self._load_user_courses(user_id)
        id_by_name = {c.title: str(c.id) for c in courses}
        records = self._collect_topic_records(
            user_id, since_utc=since_utc, course_id_by_name=id_by_name
        )
        assessments = self.mastery_analyzer.assess(records)
        _, coverages = self._build_course_metrics(user_id, since_utc=since_utc)

        recs = self.recommendation_engine.recommend(
            assessments=assessments,
            course_coverages=coverages,
            due_flashcards_count=due_cnt,
            overdue_flashcards_count=overdue_cnt,
            reviews_completed_today=reviewed_today,
            daily_review_limit=daily_limit,
            limit=limit,
        )
        return {
            "range": range_key,
            "window_label": window_label,
            "items": [r.__dict__ for r in recs],
        }

    def get_insights_feed(
        self,
        user_id: uuid.UUID,
        *,
        range_key: str = "30d",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        since_utc, prev_since_utc, window_label = _window_bounds(range_key, now_utc)
        courses = self._load_user_courses(user_id)
        id_by_name = {c.title: str(c.id) for c in courses}

        cur_records = self._collect_topic_records(
            user_id, since_utc=since_utc, course_id_by_name=id_by_name
        )
        cur_obj = [
            r
            for r in cur_records
            if r.source_kind == "quiz" and r.is_objective and not r.is_skipped
        ]
        cur_acc = (
            round((sum(1 for r in cur_obj if r.is_correct is True) / len(cur_obj)) * 100.0, 1)
            if cur_obj
            else None
        )

        prev_obj_attempts = 0
        prev_acc: float | None = None
        prev_sessions = 0
        if since_utc is not None and prev_since_utc is not None:
            all_prev = self._collect_topic_records(
                user_id, since_utc=prev_since_utc, course_id_by_name=id_by_name
            )
            prev_obj = [
                r
                for r in all_prev
                if r.observed_at < since_utc
                and r.source_kind == "quiz"
                and r.is_objective
                and not r.is_skipped
            ]
            prev_obj_attempts = len(prev_obj)
            if prev_obj:
                prev_acc = round(
                    (sum(1 for r in prev_obj if r.is_correct is True) / len(prev_obj)) * 100.0, 1
                )
            prev_sessions = int(
                self.db.scalar(
                    select(func.count(StudySession.id)).where(
                        StudySession.user_id == user_id,
                        StudySession.started_at >= prev_since_utc,
                        StudySession.started_at < since_utc,
                        (StudySession.attempted_count > 0) | (StudySession.status == "completed"),
                    )
                )
                or 0
            )

        cur_sess_stmt = select(func.count(StudySession.id)).where(
            StudySession.user_id == user_id,
            (StudySession.attempted_count > 0) | (StudySession.status == "completed"),
        )
        if since_utc is not None:
            cur_sess_stmt = cur_sess_stmt.where(StudySession.started_at >= since_utc)
        cur_sessions = int(self.db.scalar(cur_sess_stmt) or 0)

        assessments = self.mastery_analyzer.assess(cur_records)
        _, coverages = self._build_course_metrics(user_id, since_utc=since_utc)

        insights = self.insight_generator.generate(
            current_obj_attempts=len(cur_obj),
            current_obj_accuracy=cur_acc,
            prev_obj_attempts=prev_obj_attempts,
            prev_obj_accuracy=prev_acc,
            current_sessions=cur_sessions,
            prev_sessions=prev_sessions,
            course_coverages=coverages,
            assessments=assessments,
            window_label=window_label,
        )
        return {
            "range": range_key,
            "window_label": window_label,
            "items": [ins.__dict__ for ins in insights],
        }
