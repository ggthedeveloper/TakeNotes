"""Evidence-based analytics, mastery, coverage, and recommendation engines for RAG-9."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.rag.spaced_repetition import as_utc

MasteryLevel = Literal[
    "insufficient_evidence",
    "emerging",
    "developing",
    "proficient",
    "strong_evidence",
]


@dataclass(frozen=True)
class TopicActivityRecord:
    topic: str
    course_id: str | None
    course_name: str
    source_kind: Literal["quiz", "flashcard"]
    is_objective: bool
    is_correct: bool | None
    is_skipped: bool
    score: float
    session_id: str | None
    observed_at: datetime


@dataclass
class TopicMasteryAssessment:
    topic: str
    course_id: str | None
    course_name: str
    mastery_level: MasteryLevel
    observation_count: int
    objective_attempts: int
    objective_correct: int
    objective_accuracy_percent: float | None
    flashcard_reviews: int
    distinct_sessions: int
    weighted_score: float | None
    recent_trend: Literal["improving", "declining", "stable", "insufficient_data"]
    last_observed_at: datetime | None
    explanation: str
    is_derived_indicator: bool = True


class TopicMasteryAnalyzer:
    """Classifies topic mastery strictly from minimum evidence thresholds."""

    def assess(
        self,
        records: list[TopicActivityRecord],
        *,
        min_observations: int = 4,
        strong_min_observations: int = 6,
        strong_min_sessions: int = 2,
    ) -> list[TopicMasteryAssessment]:
        grouped: dict[tuple[str, str], list[TopicActivityRecord]] = defaultdict(list)
        for rec in records:
            key = (rec.course_name or "General", rec.topic or "General")
            grouped[key].append(rec)

        results: list[TopicMasteryAssessment] = []
        for (course_name, topic), items in grouped.items():
            items_sorted = sorted(items, key=lambda r: as_utc(r.observed_at))
            obs_count = len(items_sorted)
            course_id = next((r.course_id for r in items_sorted if r.course_id), None)
            last_obs = as_utc(items_sorted[-1].observed_at) if items_sorted else None

            obj_items = [r for r in items_sorted if r.source_kind == "quiz" and r.is_objective]
            obj_attempts = sum(1 for r in obj_items if not r.is_skipped)
            obj_correct = sum(1 for r in obj_items if not r.is_skipped and r.is_correct is True)
            obj_acc = (
                round((obj_correct / obj_attempts) * 100.0, 1) if obj_attempts > 0 else None
            )

            fc_reviews = sum(1 for r in items_sorted if r.source_kind == "flashcard")
            sessions = {r.session_id for r in items_sorted if r.session_id}
            distinct_sessions = len(sessions)

            weighted_sum = 0.0
            weight_total = 0.0
            for r in items_sorted:
                w = 1.5 if r.source_kind == "quiz" else 1.0
                val = 0.2 if r.is_skipped else max(0.0, min(1.0, float(r.score)))
                weighted_sum += val * w
                weight_total += w

            weighted_score = (
                round((weighted_sum / weight_total) * 100.0, 1) if weight_total > 0 else None
            )

            # Trend comparison requires >= 2 observations in each half
            trend: Literal["improving", "declining", "stable", "insufficient_data"] = (
                "insufficient_data"
            )
            if obs_count >= 4:
                mid = obs_count // 2
                early = items_sorted[:mid]
                recent = items_sorted[mid:]
                if len(early) >= 2 and len(recent) >= 2:
                    early_avg = sum(r.score for r in early) / len(early)
                    recent_avg = sum(r.score for r in recent) / len(recent)
                    diff = recent_avg - early_avg
                    if diff >= 0.12:
                        trend = "improving"
                    elif diff <= -0.12:
                        trend = "declining"
                    else:
                        trend = "stable"

            if obs_count < min_observations or weighted_score is None:
                level: MasteryLevel = "insufficient_evidence"
                explanation = (
                    f"Insufficient evidence: {obs_count} recorded observation(s) "
                    f"(minimum {min_observations} required before classifying mastery)."
                )
            elif weighted_score < 55.0:
                level = "emerging"
                explanation = self._format_explanation(
                    "Emerging",
                    obs_count,
                    obj_attempts,
                    obj_acc,
                    fc_reviews,
                    distinct_sessions,
                    trend,
                )
            elif weighted_score < 75.0:
                level = "developing"
                explanation = self._format_explanation(
                    "Developing",
                    obs_count,
                    obj_attempts,
                    obj_acc,
                    fc_reviews,
                    distinct_sessions,
                    trend,
                )
            elif (
                weighted_score >= 88.0
                and obs_count >= max(min_observations, strong_min_observations)
                and distinct_sessions >= strong_min_sessions
            ):
                level = "strong_evidence"
                explanation = self._format_explanation(
                    "Strong evidence of mastery",
                    obs_count,
                    obj_attempts,
                    obj_acc,
                    fc_reviews,
                    distinct_sessions,
                    trend,
                )
            else:
                level = "proficient"
                explanation = self._format_explanation(
                    "Proficient",
                    obs_count,
                    obj_attempts,
                    obj_acc,
                    fc_reviews,
                    distinct_sessions,
                    trend,
                )

            results.append(
                TopicMasteryAssessment(
                    topic=topic,
                    course_id=course_id,
                    course_name=course_name,
                    mastery_level=level,
                    observation_count=obs_count,
                    objective_attempts=obj_attempts,
                    objective_correct=obj_correct,
                    objective_accuracy_percent=obj_acc,
                    flashcard_reviews=fc_reviews,
                    distinct_sessions=distinct_sessions,
                    weighted_score=weighted_score,
                    recent_trend=trend,
                    last_observed_at=last_obs,
                    explanation=explanation,
                )
            )

        order = {
            "emerging": 0,
            "developing": 1,
            "insufficient_evidence": 2,
            "proficient": 3,
            "strong_evidence": 4,
        }
        results.sort(key=lambda a: (order[a.mastery_level], -a.observation_count, a.topic))
        return results

    @staticmethod
    def _format_explanation(
        label: str,
        obs_count: int,
        obj_attempts: int,
        obj_acc: float | None,
        fc_reviews: int,
        distinct_sessions: int,
        trend: str,
    ) -> str:
        parts = [f"{obs_count} total observations"]
        if obj_attempts > 0 and obj_acc is not None:
            parts.append(f"{obj_attempts} objective questions answered with {obj_acc}% accuracy")
        if fc_reviews > 0:
            parts.append(f"{fc_reviews} flashcard review(s)")
        if distinct_sessions > 0:
            parts.append(f"across {distinct_sessions} study session(s)")
        if trend != "insufficient_data":
            parts.append(f"recent trend: {trend}")
        return f"{label}: " + ", ".join(parts) + "."


@dataclass(frozen=True)
class CourseCoverageSummary:
    course_id: str
    course_name: str
    total_lectures: int
    indexed_lectures: int
    studied_lectures: int
    unstudied_lectures: list[str]
    study_sessions_count: int
    flashcard_reviews_count: int
    coverage_status: Literal["no_activity", "partial_activity", "active"]
    note: str


@dataclass(frozen=True)
class TopicGapItem:
    topic: str
    course_name: str
    gap_type: Literal[
        "insufficient_practice",
        "inconsistent_performance",
        "declining_performance",
        "stale_review",
        "strong_but_limited_evidence",
    ]
    observation_count: int
    detail: str


class LearningCoverageAnalyzer:
    """Identifies unstudied courses/lectures and topic gaps without fabricating syllabus data."""

    def analyze_gaps(
        self,
        *,
        assessments: list[TopicMasteryAssessment],
        now: datetime,
        stale_days: int = 14,
    ) -> list[TopicGapItem]:
        now_utc = as_utc(now)
        stale_cutoff = now_utc - timedelta(days=max(1, stale_days))
        gaps: list[TopicGapItem] = []

        for a in assessments:
            if a.mastery_level == "insufficient_evidence":
                if (
                    a.objective_accuracy_percent is not None
                    and a.objective_accuracy_percent >= 80.0
                    and a.observation_count >= 1
                ):
                    gaps.append(
                        TopicGapItem(
                            topic=a.topic,
                            course_name=a.course_name,
                            gap_type="strong_but_limited_evidence",
                            observation_count=a.observation_count,
                            detail=(
                                f"Strong early accuracy ({a.objective_accuracy_percent}%), "
                                f"but only {a.observation_count} observation(s) recorded."
                            ),
                        )
                    )
                else:
                    gaps.append(
                        TopicGapItem(
                            topic=a.topic,
                            course_name=a.course_name,
                            gap_type="insufficient_practice",
                            observation_count=a.observation_count,
                            detail=(
                                f"Only {a.observation_count} observation(s); "
                                "more practice needed before assessing mastery."
                            ),
                        )
                    )
                continue

            if a.recent_trend == "declining":
                gaps.append(
                    TopicGapItem(
                        topic=a.topic,
                        course_name=a.course_name,
                        gap_type="declining_performance",
                        observation_count=a.observation_count,
                        detail="Recent performance declined compared to earlier observations.",
                    )
                )
            elif a.mastery_level in ("emerging", "developing"):
                gaps.append(
                    TopicGapItem(
                        topic=a.topic,
                        course_name=a.course_name,
                        gap_type="inconsistent_performance",
                        observation_count=a.observation_count,
                        detail=a.explanation,
                    )
                )

            if a.last_observed_at is not None and as_utc(a.last_observed_at) < stale_cutoff:
                    gaps.append(
                        TopicGapItem(
                            topic=a.topic,
                            course_name=a.course_name,
                            gap_type="stale_review",
                            observation_count=a.observation_count,
                            detail=(
                                "No recorded study or review activity in the last "
                                f"{stale_days} days."
                            ),
                        )
                    )

        return gaps


@dataclass(frozen=True)
class LearningRecommendation:
    recommendation_id: str
    category: str
    title: str
    reason: str
    priority_score: float
    course_name: str | None
    topic: str | None
    lecture_title: str | None
    destination_route: str
    action_label: str


class LearningRecommendationEngine:
    """Produces deterministic, deduplicated, preference-aware next-action recommendations."""

    def recommend(
        self,
        *,
        assessments: list[TopicMasteryAssessment],
        course_coverages: list[CourseCoverageSummary],
        due_flashcards_count: int,
        overdue_flashcards_count: int,
        reviews_completed_today: int,
        daily_review_limit: int,
        limit: int = 8,
    ) -> list[LearningRecommendation]:
        recs: list[LearningRecommendation] = []
        seen_keys: set[tuple[str, str | None, str | None]] = set()

        def _add(rec: LearningRecommendation) -> None:
            key = (rec.category, rec.course_name, rec.topic)
            if key in seen_keys:
                return
            seen_keys.add(key)
            recs.append(rec)

        # 1. Due/overdue flashcards (only if cards are due and daily limit not reached)
        total_due = due_flashcards_count + overdue_flashcards_count
        if total_due > 0 and reviews_completed_today < daily_review_limit:
            prio = min(98.0, 75.0 + overdue_flashcards_count * 4.0 + due_flashcards_count * 1.5)
            _add(
                LearningRecommendation(
                    recommendation_id="rec-due-flashcards",
                    category="due_flashcards",
                    title="Review due flashcards",
                    reason=(
                        f"You have {overdue_flashcards_count} overdue and {due_flashcards_count} "
                        f"due flashcards today ({reviews_completed_today}/{daily_review_limit} "
                        "daily review limit used)."
                    ),
                    priority_score=round(prio, 1),
                    course_name=None,
                    topic=None,
                    lecture_title=None,
                    destination_route="/revision",
                    action_label="Open Revision Queue",
                )
            )

        # 2. Declining or low-accuracy topics with sufficient evidence
        for a in assessments:
            if a.mastery_level == "emerging":
                _add(
                    LearningRecommendation(
                        recommendation_id=f"rec-practice-{a.course_name}-{a.topic}",
                        category="low_accuracy_topic",
                        title=f"Practice {a.topic}",
                        reason=a.explanation,
                        priority_score=90.0,
                        course_name=a.course_name,
                        topic=a.topic,
                        lecture_title=None,
                        destination_route="/study",
                        action_label="Generate Practice Quiz",
                    )
                )
            elif a.recent_trend == "declining":
                _add(
                    LearningRecommendation(
                        recommendation_id=f"rec-decline-{a.course_name}-{a.topic}",
                        category="declining_topic",
                        title=f"Review declining topic: {a.topic}",
                        reason=f"Recent performance on {a.topic} declined. {a.explanation}",
                        priority_score=84.0,
                        course_name=a.course_name,
                        topic=a.topic,
                        lecture_title=None,
                        destination_route="/study",
                        action_label="Review in Study Workspace",
                    )
                )
            elif a.mastery_level == "insufficient_evidence" and a.observation_count > 0:
                _add(
                    LearningRecommendation(
                        recommendation_id=f"rec-gather-{a.course_name}-{a.topic}",
                        category="insufficient_evidence_quiz",
                        title=f"Complete a short quiz on {a.topic}",
                        reason=(
                            f"Only {a.observation_count} observation(s) recorded for {a.topic}. "
                            "More practice is needed to assess mastery."
                        ),
                        priority_score=62.0,
                        course_name=a.course_name,
                        topic=a.topic,
                        lecture_title=None,
                        destination_route="/study",
                        action_label="Start Practice",
                    )
                )

        # 3. Courses with low or no recorded study activity
        for cov in course_coverages:
            if cov.coverage_status == "no_activity" and cov.total_lectures > 0:
                _add(
                    LearningRecommendation(
                        recommendation_id=f"rec-course-{cov.course_id}",
                        category="inactive_course",
                        title=f"Begin studying {cov.course_name}",
                        reason=(
                            f"{cov.course_name} has {cov.total_lectures} lecture(s) with no "
                            "recorded study sessions or flashcard reviews yet."
                        ),
                        priority_score=68.0,
                        course_name=cov.course_name,
                        topic=None,
                        lecture_title=cov.unstudied_lectures[0] if cov.unstudied_lectures else None,
                        destination_route="/study",
                        action_label="Create Study Material",
                    )
                )

        recs.sort(key=lambda r: (-r.priority_score, r.title))
        return recs[: max(1, limit)]


@dataclass(frozen=True)
class LearningInsight:
    insight_id: str
    kind: Literal["observed_trend", "course_distribution", "topic_evidence", "empty_history"]
    title: str
    description: str
    sample_size: int
    window_label: str


class LearningInsightGenerator:
    """Generates non-causal, sample-size-aware learning insights from stored records."""

    def generate(
        self,
        *,
        current_obj_attempts: int,
        current_obj_accuracy: float | None,
        prev_obj_attempts: int,
        prev_obj_accuracy: float | None,
        current_sessions: int,
        prev_sessions: int,
        course_coverages: list[CourseCoverageSummary],
        assessments: list[TopicMasteryAssessment],
        window_label: str,
    ) -> list[LearningInsight]:
        insights: list[LearningInsight] = []

        if (
            current_obj_attempts == 0
            and current_sessions == 0
            and not assessments
        ):
            insights.append(
                LearningInsight(
                    insight_id="ins-empty",
                    kind="empty_history",
                    title="No recorded study activity in this window",
                    description=(
                        "Complete a practice quiz or flashcard review session to see "
                        "evidence-based accuracy trends and topic mastery indicators."
                    ),
                    sample_size=0,
                    window_label=window_label,
                )
            )
            return insights

        if (
            current_obj_attempts >= 3
            and prev_obj_attempts >= 3
            and current_obj_accuracy is not None
            and prev_obj_accuracy is not None
        ):
            delta = round(current_obj_accuracy - prev_obj_accuracy, 1)
            direction = (
                "improved"
                if delta > 2.0
                else "declined"
                if delta < -2.0
                else "remained steady"
            )
            insights.append(
                LearningInsight(
                    insight_id="ins-acc-compare",
                    kind="observed_trend",
                    title=f"Objective quiz accuracy {direction}",
                    description=(
                        f"Your objective quiz accuracy moved from {prev_obj_accuracy}% "
                        f"({prev_obj_attempts} questions) in the prior period to "
                        f"{current_obj_accuracy}% ({current_obj_attempts} questions) in "
                        f"{window_label}."
                    ),
                    sample_size=current_obj_attempts + prev_obj_attempts,
                    window_label=window_label,
                )
            )

        if current_sessions > prev_sessions and prev_sessions > 0:
            insights.append(
                LearningInsight(
                    insight_id="ins-sessions-up",
                    kind="observed_trend",
                    title="More study sessions completed",
                    description=(
                        f"You completed {current_sessions} study session(s) in {window_label}, "
                        f"compared to {prev_sessions} in the prior period."
                    ),
                    sample_size=current_sessions + prev_sessions,
                    window_label=window_label,
                )
            )

        if len(course_coverages) >= 2:
            active_courses = [c for c in course_coverages if c.coverage_status != "no_activity"]
            inactive_courses = [c for c in course_coverages if c.coverage_status == "no_activity"]
            if active_courses and inactive_courses:
                insights.append(
                    LearningInsight(
                        insight_id="ins-course-conc",
                        kind="course_distribution",
                        title="Study activity concentrated in subset of courses",
                        description=(
                            f"Recorded activity appears in {len(active_courses)} course(s), while "
                            f"{len(inactive_courses)} other course(s) have no recorded study "
                            "activity in this window."
                        ),
                        sample_size=len(course_coverages),
                        window_label=window_label,
                    )
                )

        for a in assessments[:3]:
            if a.mastery_level == "strong_evidence" and a.recent_trend == "improving":
                insights.append(
                    LearningInsight(
                        insight_id=f"ins-topic-strong-{a.topic}",
                        kind="topic_evidence",
                        title=f"Consistent performance in {a.topic}",
                        description=a.explanation,
                        sample_size=a.observation_count,
                        window_label=window_label,
                    )
                )
            elif a.mastery_level == "insufficient_evidence":
                insights.append(
                    LearningInsight(
                        insight_id=f"ins-topic-insuff-{a.topic}",
                        kind="topic_evidence",
                        title=f"Insufficient activity for {a.topic}",
                        description=a.explanation,
                        sample_size=a.observation_count,
                        window_label=window_label,
                    )
                )

        return insights
