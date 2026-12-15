"""Deterministic, evidence-based weak-topic detection for Phase RAG-8."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.rag.spaced_repetition import as_utc


@dataclass(frozen=True)
class QuizObservation:
    topic: str
    course_name: str
    is_correct: bool | None
    is_skipped: bool
    score: float
    observed_at: datetime


@dataclass(frozen=True)
class FlashcardObservation:
    topic: str
    course_name: str
    rating: str
    is_overdue: bool
    is_difficult_marked: bool
    observed_at: datetime


@dataclass
class TopicEvaluation:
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
    reasons: list[str] = field(default_factory=list)


class WeakTopicAnalyzer:
    """Computes topic-level performance with minimum observation thresholds."""

    def analyze(
        self,
        *,
        quiz_observations: list[QuizObservation],
        flashcard_observations: list[FlashcardObservation],
        overdue_by_topic: dict[tuple[str, str], int] | None = None,
        difficult_by_topic: dict[tuple[str, str], int] | None = None,
        now: datetime | None = None,
        window_days: int = 30,
        min_observations: int = 3,
    ) -> list[TopicEvaluation]:
        now_utc = as_utc(now)
        cutoff = now_utc - timedelta(days=max(1, window_days))
        overdue_map = overdue_by_topic or {}
        difficult_map = difficult_by_topic or {}

        grouped: dict[tuple[str, str], dict[str, object]] = defaultdict(
            lambda: {
                "quiz": [],
                "cards": [],
            }
        )

        for q in quiz_observations:
            if as_utc(q.observed_at) < cutoff:
                continue
            key = (q.course_name or "General", q.topic or "General")
            grouped[key]["quiz"].append(q)  # type: ignore[attr-defined]

        for c in flashcard_observations:
            if as_utc(c.observed_at) < cutoff:
                continue
            key = (c.course_name or "General", c.topic or "General")
            grouped[key]["cards"].append(c)  # type: ignore[attr-defined]

        for key in set(overdue_map.keys()) | set(difficult_map.keys()):
            _ = grouped[key]

        evaluations: list[TopicEvaluation] = []
        for (course_name, topic), bucket in grouped.items():
            q_list: list[QuizObservation] = bucket["quiz"]  # type: ignore[assignment]
            c_list: list[FlashcardObservation] = bucket["cards"]  # type: ignore[assignment]

            obs_count = len(q_list) + len(c_list)
            overdue_count = overdue_map.get((course_name, topic), 0)
            difficult_count = difficult_map.get((course_name, topic), 0)

            quiz_incorrect = sum(
                1 for q in q_list if not q.is_skipped and q.is_correct is False
            )
            quiz_skipped = sum(1 for q in q_list if q.is_skipped)
            fc_again_hard = sum(1 for c in c_list if c.rating in ("again", "hard"))

            weighted_sum = 0.0
            weight_total = 0.0
            for q in q_list:
                w = 1.5
                val = 0.2 if q.is_skipped else max(0.0, min(1.0, float(q.score)))
                weighted_sum += val * w
                weight_total += w

            rating_scores = {"again": 0.0, "hard": 0.45, "good": 0.85, "easy": 1.0}
            for c in c_list:
                w = 1.0
                val = rating_scores.get(c.rating, 0.7)
                weighted_sum += val * w
                weight_total += w

            perf_score = (
                round((weighted_sum / weight_total) * 100.0, 1) if weight_total > 0 else 100.0
            )

            reasons: list[str] = []
            if obs_count < min_observations:
                is_weak = False
            else:
                is_weak = perf_score < 70.0 or (overdue_count >= 2 and perf_score < 80.0)
                if quiz_incorrect > 0:
                    reasons.append(
                        f"You answered {quiz_incorrect} of {len(q_list)} "
                        "quiz questions incorrectly."
                    )
                if quiz_skipped > 0:
                    reasons.append(f"You skipped {quiz_skipped} quiz questions on this topic.")
                if fc_again_hard > 0:
                    reasons.append(
                        f"You rated {fc_again_hard} of {len(c_list)} "
                        "flashcard reviews as Again or Hard."
                    )
                if overdue_count > 0:
                    reasons.append(f"This topic has {overdue_count} overdue flashcards.")
                if difficult_count > 0:
                    reasons.append(
                        f"You marked {difficult_count} flashcards in this topic as difficult."
                    )

            evaluations.append(
                TopicEvaluation(
                    topic=topic,
                    course_name=course_name,
                    observation_count=obs_count,
                    quiz_attempts=len(q_list),
                    quiz_incorrect=quiz_incorrect,
                    quiz_skipped=quiz_skipped,
                    flashcard_reviews=len(c_list),
                    flashcard_again_hard=fc_again_hard,
                    overdue_cards=overdue_count,
                    difficult_cards=difficult_count,
                    performance_score=perf_score,
                    is_weak=is_weak,
                    reasons=reasons,
                )
            )

        evaluations.sort(
            key=lambda e: (not e.is_weak, e.performance_score, -e.observation_count, e.topic)
        )
        return evaluations
