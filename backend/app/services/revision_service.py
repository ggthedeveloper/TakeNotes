"""Service layer for Phase RAG-8 spaced repetition, dashboard, weak topics, and calendar."""

from __future__ import annotations

import json
import random
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.db.models.revision import FlashcardReviewLog, FlashcardReviewState, StudyPreference
from app.db.models.study import (
    StudyFlashcard,
    StudyMaterial,
    StudyQuizQuestion,
    StudySession,
    StudySessionResponse,
)
from app.providers.secret_store import MacOSKeychainSecretStore, SecretStore
from app.rag.spaced_repetition import (
    DEFAULT_EASE_FACTOR,
    ReviewRating,
    ReviewScheduleInput,
    as_utc,
    compute_next_schedule,
    local_day_bounds,
    resolve_timezone,
)
from app.rag.weak_topics import (
    FlashcardObservation,
    QuizObservation,
    TopicEvaluation,
    WeakTopicAnalyzer,
)
from app.services.study_service import StudyService

_WEEKDAY_CODES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return default


def _in_quiet_hours(local_dt: datetime, start_hhmm: str | None, end_hhmm: str | None) -> bool:
    if not start_hhmm or not end_hhmm:
        return False
    try:
        sh, sm = (int(x) for x in start_hhmm.split(":"))
        eh, em = (int(x) for x in end_hhmm.split(":"))
    except ValueError:
        return False
    cur = local_dt.hour * 60 + local_dt.minute
    start_m = sh * 60 + sm
    end_m = eh * 60 + em
    if start_m <= end_m:
        return start_m <= cur < end_m
    return cur >= start_m or cur < end_m


class RevisionService:
    """Orchestrates spaced repetition scheduling, weak-topic analysis, and local calendar."""

    def __init__(
        self,
        db: Session,
        *,
        settings: Settings | None = None,
        secret_store: SecretStore | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.secret_store: SecretStore = secret_store or MacOSKeychainSecretStore()
        self.weak_analyzer = WeakTopicAnalyzer()

    def get_preferences(self, user_id: uuid.UUID) -> StudyPreference:
        pref = self.db.scalar(
            select(StudyPreference).where(StudyPreference.user_id == user_id)
        )
        if pref is None:
            pref = StudyPreference(user_id=user_id)
            self.db.add(pref)
            try:
                self.db.commit()
                self.db.refresh(pref)
            except IntegrityError:
                self.db.rollback()
                pref = self.db.scalar(
                    select(StudyPreference).where(StudyPreference.user_id == user_id)
                )
                if pref is None:
                    raise
        return pref

    def update_preferences(
        self,
        user_id: uuid.UUID,
        *,
        daily_review_limit: int | None = None,
        daily_new_limit: int | None = None,
        daily_study_target: int | None = None,
        preferred_study_days: list[str] | None = None,
        timezone_name: str | None = None,
        quiet_hours_start: str | None = None,
        quiet_hours_end: str | None = None,
        max_interval_days: int | None = None,
        show_streaks: bool | None = None,
        reminders_enabled: bool | None = None,
    ) -> StudyPreference:
        pref = self.get_preferences(user_id)
        if daily_review_limit is not None:
            pref.daily_review_limit = max(1, min(500, daily_review_limit))
        if daily_new_limit is not None:
            pref.daily_new_limit = max(0, min(200, daily_new_limit))
        if daily_study_target is not None:
            pref.daily_study_target = max(1, min(500, daily_study_target))
        if preferred_study_days is not None:
            valid = [d.lower() for d in preferred_study_days if d.lower() in _WEEKDAY_CODES]
            pref.preferred_study_days_json = json.dumps(valid or _WEEKDAY_CODES)
        if timezone_name is not None:
            resolve_timezone(timezone_name)
            pref.timezone = timezone_name.strip() or "UTC"
        if quiet_hours_start is not None:
            pref.quiet_hours_start = quiet_hours_start or None
        if quiet_hours_end is not None:
            pref.quiet_hours_end = quiet_hours_end or None
        if max_interval_days is not None:
            pref.max_interval_days = max(7, min(3650, max_interval_days))
        if show_streaks is not None:
            pref.show_streaks = show_streaks
        if reminders_enabled is not None:
            pref.reminders_enabled = reminders_enabled
        self.db.commit()
        self.db.refresh(pref)
        return pref

    def _get_today_review_counts(
        self, user_id: uuid.UUID, start_utc: datetime, end_utc: datetime
    ) -> tuple[int, int]:
        total_today = (
            self.db.scalar(
                select(func.count(FlashcardReviewLog.id)).where(
                    FlashcardReviewLog.user_id == user_id,
                    FlashcardReviewLog.reviewed_at >= start_utc,
                    FlashcardReviewLog.reviewed_at < end_utc,
                )
            )
            or 0
        )
        new_today = (
            self.db.scalar(
                select(func.count(FlashcardReviewLog.id)).where(
                    FlashcardReviewLog.user_id == user_id,
                    FlashcardReviewLog.previous_state == "new",
                    FlashcardReviewLog.reviewed_at >= start_utc,
                    FlashcardReviewLog.reviewed_at < end_utc,
                )
            )
            or 0
        )
        return int(total_today), int(new_today)

    def get_review_queue(
        self,
        user_id: uuid.UUID,
        *,
        queue_filter: str = "due",
        material_id: uuid.UUID | None = None,
        course_name: str | None = None,
        lecture_title: str | None = None,
        topic: str | None = None,
        shuffle: bool = False,
        limit: int = 100,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        pref = self.get_preferences(user_id)
        start_utc, end_utc, _ = local_day_bounds(now_utc, pref.timezone)
        reviewed_today, new_today = self._get_today_review_counts(user_id, start_utc, end_utc)

        stmt = (
            select(StudyFlashcard, FlashcardReviewState)
            .outerjoin(
                FlashcardReviewState,
                (FlashcardReviewState.flashcard_id == StudyFlashcard.id)
                & (FlashcardReviewState.user_id == user_id),
            )
            .where(StudyFlashcard.user_id == user_id)
        )
        if material_id is not None:
            stmt = stmt.where(StudyFlashcard.material_id == material_id)
        if course_name:
            stmt = stmt.where(StudyFlashcard.course_name == course_name)
        if lecture_title:
            stmt = stmt.where(StudyFlashcard.lecture_title == lecture_title)
        if topic:
            stmt = stmt.where(StudyFlashcard.topic == topic)

        rows = self.db.execute(stmt).all()

        weak_evals = self.get_weak_topics(user_id, now=now_utc)
        weak_topic_set = {
            (e.course_name.lower(), e.topic.lower()) for e in weak_evals if e.is_weak
        }

        overdue_items: list[tuple[StudyFlashcard, FlashcardReviewState | None]] = []
        learning_items: list[tuple[StudyFlashcard, FlashcardReviewState | None]] = []
        due_today_items: list[tuple[StudyFlashcard, FlashcardReviewState | None]] = []
        new_items: list[tuple[StudyFlashcard, FlashcardReviewState | None]] = []
        review_items: list[tuple[StudyFlashcard, FlashcardReviewState | None]] = []
        all_items: list[tuple[StudyFlashcard, FlashcardReviewState | None]] = []

        for card, state in rows:
            all_items.append((card, state))
            lstate = state.learning_state if state is not None else "new"
            next_at = as_utc(state.next_review_at) if (state and state.next_review_at) else None

            if lstate == "new" or state is None:
                new_items.append((card, state))
                continue
            if lstate == "review":
                review_items.append((card, state))
            if lstate in ("learning", "relearning"):
                if next_at is None or next_at < end_utc:
                    learning_items.append((card, state))
                continue
            if next_at is not None and next_at < start_utc:
                overdue_items.append((card, state))
            elif next_at is not None and next_at < end_utc:
                due_today_items.append((card, state))

        def _priority_key(pair: tuple[StudyFlashcard, FlashcardReviewState | None]) -> tuple:
            c, st = pair
            is_weak = (
                (c.course_name or "General").lower(),
                (c.topic or "General").lower(),
            ) in weak_topic_set
            lapses = st.lapse_count if st else 0
            due_ts = (
                as_utc(st.next_review_at).timestamp() if (st and st.next_review_at) else 0.0
            )
            return (not is_weak, -lapses, due_ts, c.sequence_number)

        overdue_items.sort(key=_priority_key)
        learning_items.sort(key=_priority_key)
        due_today_items.sort(key=_priority_key)

        if queue_filter == "overdue":
            selected = overdue_items
        elif queue_filter == "new":
            selected = new_items
        elif queue_filter == "learning":
            selected = learning_items
        elif queue_filter == "review":
            selected = review_items
        elif queue_filter == "all":
            selected = all_items
        else:
            # Personalized "due" queue: overdue -> learning/relearning -> due today -> new (capped)
            new_allowance = max(0, pref.daily_new_limit - new_today)
            review_allowance = max(0, pref.daily_review_limit - reviewed_today)
            combined = overdue_items + learning_items + due_today_items + new_items[:new_allowance]
            selected = combined[:review_allowance] if review_allowance > 0 else []

        if shuffle and len(selected) > 1:
            rng = random.Random(42) if self.settings.APP_ENV == "test" else random.SystemRandom()
            rng.shuffle(selected)

        selected = selected[: max(1, min(500, limit))]
        items = []
        for card, state in selected:
            cits = _json_loads(card.citations_json, [])
            lstate = state.learning_state if state is not None else "new"
            next_at = as_utc(state.next_review_at) if (state and state.next_review_at) else None
            is_overdue = bool(next_at is not None and next_at < start_utc)
            items.append(
                {
                    "flashcard_id": card.id,
                    "material_id": card.material_id,
                    "card_type": card.card_type,
                    "prompt": card.prompt,
                    "answer": card.answer,
                    "explanation": card.explanation,
                    "topic": card.topic,
                    "course_name": card.course_name,
                    "lecture_title": card.lecture_title,
                    "citations": cits if isinstance(cits, list) else [],
                    "learning_state": lstate,
                    "is_overdue": is_overdue,
                    "review_count": state.review_count if state else 0,
                    "lapse_count": state.lapse_count if state else 0,
                    "ease_factor": state.ease_factor if state else DEFAULT_EASE_FACTOR,
                    "interval_days": state.interval_days if state else 0.0,
                    "next_review_at": next_at,
                    "last_reviewed_at": (
                        as_utc(state.last_reviewed_at)
                        if (state and state.last_reviewed_at)
                        else None
                    ),
                }
            )

        return {
            "items": items,
            "total": len(items),
            "counts": {
                "overdue": len(overdue_items),
                "due_today": len(due_today_items),
                "learning": len(learning_items),
                "new": len(new_items),
                "total_cards": len(all_items),
                "reviewed_today": reviewed_today,
            },
        }

    def submit_review(
        self,
        user_id: uuid.UUID,
        *,
        flashcard_id: uuid.UUID,
        rating: ReviewRating,
        session_id: uuid.UUID | None = None,
        client_review_id: str | None = None,
        now: datetime | None = None,
    ) -> tuple[FlashcardReviewState, FlashcardReviewLog, bool]:
        card = self.db.scalar(
            select(StudyFlashcard).where(
                StudyFlashcard.id == flashcard_id,
                StudyFlashcard.user_id == user_id,
            )
        )
        if card is None:
            raise NotFoundError("Flashcard not found.")

        if rating not in ("again", "hard", "good", "easy"):
            raise BadRequestError(f"Unsupported review rating '{rating}'.")

        clean_client_id = client_review_id.strip() if client_review_id else None
        if clean_client_id:
            existing_log = self.db.scalar(
                select(FlashcardReviewLog).where(
                    FlashcardReviewLog.user_id == user_id,
                    FlashcardReviewLog.client_review_id == clean_client_id,
                )
            )
            if existing_log is not None:
                existing_state = self.db.scalar(
                    select(FlashcardReviewState).where(
                        FlashcardReviewState.user_id == user_id,
                        FlashcardReviewState.flashcard_id == flashcard_id,
                    )
                )
                if existing_state is not None:
                    return existing_state, existing_log, True

        pref = self.get_preferences(user_id)
        now_utc = as_utc(now)

        state = self.db.scalar(
            select(FlashcardReviewState).where(
                FlashcardReviewState.user_id == user_id,
                FlashcardReviewState.flashcard_id == flashcard_id,
            )
        )
        if state is None:
            state = FlashcardReviewState(
                user_id=user_id,
                flashcard_id=flashcard_id,
                learning_state="new",
                review_count=0,
                consecutive_correct=0,
                lapse_count=0,
                ease_factor=DEFAULT_EASE_FACTOR,
                interval_days=0.0,
            )
            self.db.add(state)
            self.db.flush()

        prev_state = state.learning_state
        prev_interval = state.interval_days
        prev_ease = state.ease_factor
        scheduled_for = state.next_review_at

        sched = compute_next_schedule(
            ReviewScheduleInput(
                learning_state=prev_state,  # type: ignore[arg-type]
                review_count=state.review_count,
                consecutive_correct=state.consecutive_correct,
                lapse_count=state.lapse_count,
                ease_factor=state.ease_factor,
                interval_days=state.interval_days,
                next_review_at=state.next_review_at,
                rating=rating,
                now=now_utc,
                max_interval_days=pref.max_interval_days,
            )
        )

        state.learning_state = sched.learning_state
        state.review_count = sched.review_count
        state.consecutive_correct = sched.consecutive_correct
        state.lapse_count = sched.lapse_count
        state.ease_factor = sched.ease_factor
        state.interval_days = sched.interval_days
        state.last_rating = rating
        state.last_reviewed_at = sched.last_reviewed_at
        state.next_review_at = sched.next_review_at
        state.last_client_review_id = clean_client_id

        if rating in ("again", "hard"):
            card.mastery_status = "difficult"
        elif sched.learning_state == "review":
            card.mastery_status = "known"

        log = FlashcardReviewLog(
            user_id=user_id,
            flashcard_id=flashcard_id,
            session_id=session_id,
            client_review_id=clean_client_id,
            rating=rating,
            previous_state=prev_state,
            new_state=sched.learning_state,
            previous_interval_days=prev_interval,
            new_interval_days=sched.interval_days,
            previous_ease_factor=prev_ease,
            new_ease_factor=sched.ease_factor,
            reviewed_at=sched.last_reviewed_at,
            scheduled_for_at=scheduled_for,
        )
        self.db.add(log)
        self.db.commit()
        self.db.refresh(state)
        self.db.refresh(log)
        return state, log, False

    def list_review_logs(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[FlashcardReviewLog], int]:
        total = (
            self.db.scalar(
                select(func.count(FlashcardReviewLog.id)).where(
                    FlashcardReviewLog.user_id == user_id
                )
            )
            or 0
        )
        rows = list(
            self.db.scalars(
                select(FlashcardReviewLog)
                .where(FlashcardReviewLog.user_id == user_id)
                .order_by(FlashcardReviewLog.reviewed_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        return rows, int(total)

    def get_weak_topics(
        self,
        user_id: uuid.UUID,
        *,
        window_days: int = 30,
        min_observations: int = 3,
        now: datetime | None = None,
    ) -> list[TopicEvaluation]:
        now_utc = as_utc(now)

        # Load user's quiz responses with question + material metadata
        q_rows = self.db.execute(
            select(StudySessionResponse, StudyQuizQuestion, StudyMaterial)
            .join(StudyQuizQuestion, StudySessionResponse.question_id == StudyQuizQuestion.id)
            .join(StudyMaterial, StudyQuizQuestion.material_id == StudyMaterial.id)
            .where(StudySessionResponse.user_id == user_id)
        ).all()

        quiz_obs: list[QuizObservation] = []
        for resp, q, mat in q_rows:
            c_name = "General"
            t_name = (
                mat.topic
                if mat.topic and not q.topic
                else (q.topic or mat.topic or "General")
            )
            cits = _json_loads(q.citations_json, [])
            if isinstance(cits, list) and cits and isinstance(cits[0], dict):
                c_name = str(cits[0].get("course_name") or "General")
            quiz_obs.append(
                QuizObservation(
                    topic=t_name,
                    course_name=c_name,
                    is_correct=resp.is_correct,
                    is_skipped=resp.is_skipped,
                    score=resp.score,
                    observed_at=resp.created_at,
                )
            )

        # Load flashcard review logs with card metadata
        c_rows = self.db.execute(
            select(FlashcardReviewLog, StudyFlashcard)
            .join(StudyFlashcard, FlashcardReviewLog.flashcard_id == StudyFlashcard.id)
            .where(FlashcardReviewLog.user_id == user_id)
        ).all()

        card_obs: list[FlashcardObservation] = []
        for log, card in c_rows:
            card_obs.append(
                FlashcardObservation(
                    topic=card.topic or "General",
                    course_name=card.course_name or "General",
                    rating=log.rating,
                    is_overdue=False,
                    is_difficult_marked=card.mastery_status == "difficult",
                    observed_at=log.reviewed_at,
                )
            )

        # Overdue and difficult counts per (course, topic)
        pref = self.get_preferences(user_id)
        start_utc, _, _ = local_day_bounds(now_utc, pref.timezone)
        overdue_by_topic: dict[tuple[str, str], int] = defaultdict(int)
        difficult_by_topic: dict[tuple[str, str], int] = defaultdict(int)
        state_rows = self.db.execute(
            select(StudyFlashcard, FlashcardReviewState)
            .outerjoin(
                FlashcardReviewState,
                (FlashcardReviewState.flashcard_id == StudyFlashcard.id)
                & (FlashcardReviewState.user_id == user_id),
            )
            .where(StudyFlashcard.user_id == user_id)
        ).all()
        for card, st in state_rows:
            key = (card.course_name or "General", card.topic or "General")
            if card.mastery_status == "difficult":
                difficult_by_topic[key] += 1
            if st and st.next_review_at and as_utc(st.next_review_at) < start_utc:
                overdue_by_topic[key] += 1

        return self.weak_analyzer.analyze(
            quiz_observations=quiz_obs,
            flashcard_observations=card_obs,
            overdue_by_topic=overdue_by_topic,
            difficult_by_topic=difficult_by_topic,
            now=now_utc,
            window_days=window_days,
            min_observations=min_observations,
        )

    async def generate_targeted_practice(
        self,
        user_id: uuid.UUID,
        *,
        topic: str,
        mode: str = "quiz",
        count: int = 5,
        difficulty: str = "mixed",
        language: str = "en",
        course_ids: list[uuid.UUID] | None = None,
        lecture_ids: list[uuid.UUID] | None = None,
        provider: str | None = None,
        model: str | None = None,
        allow_external_transmission: bool = False,
    ) -> StudyMaterial:
        study_svc = StudyService(self.db, settings=self.settings, secret_store=self.secret_store)
        if mode == "flashcards":
            return await study_svc.generate_flashcards(
                user_id=user_id,
                title=f"Targeted Flashcards: {topic}",
                card_type="qa",
                count=count,
                difficulty=difficulty,
                language=language,
                topic=topic,
                course_ids=course_ids,
                lecture_ids=lecture_ids,
                provider=provider,
                model=model,
                allow_external_transmission=allow_external_transmission,
            )
        return await study_svc.generate_quiz(
            user_id=user_id,
            title=f"Targeted Practice: {topic}",
            question_types=["mcq", "true_false", "fill_blank", "short_answer"],
            count=count,
            difficulty=difficulty,
            language=language,
            topic=topic,
            course_ids=course_ids,
            lecture_ids=lecture_ids,
            provider=provider,
            model=model,
            allow_external_transmission=allow_external_transmission,
        )

    def get_calendar(
        self,
        user_id: uuid.UUID,
        *,
        view: str = "week",
        anchor_date: date | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        pref = self.get_preferences(user_id)
        tz = resolve_timezone(pref.timezone)
        _, _, today_local = local_day_bounds(now_utc, pref.timezone)
        anchor = anchor_date or today_local

        if view == "day":
            start_day = anchor
            num_days = 1
        elif view == "month":
            start_day = date(anchor.year, anchor.month, 1)
            if anchor.month == 12:
                next_month = date(anchor.year + 1, 1, 1)
            else:
                next_month = date(anchor.year, anchor.month + 1, 1)
            num_days = (next_month - start_day).days
        else:
            # Week starting Monday
            start_day = anchor - timedelta(days=anchor.weekday())
            num_days = 7

        end_day_exclusive = start_day + timedelta(days=num_days)
        preferred_days = set(_json_loads(pref.preferred_study_days_json, _WEEKDAY_CODES))

        states = list(
            self.db.scalars(
                select(FlashcardReviewState).where(FlashcardReviewState.user_id == user_id)
            )
        )
        logs = list(
            self.db.scalars(
                select(FlashcardReviewLog).where(FlashcardReviewLog.user_id == user_id)
            )
        )
        sessions = list(
            self.db.scalars(
                select(StudySession).where(
                    StudySession.user_id == user_id,
                    StudySession.status == "completed",
                )
            )
        )

        scheduled_by_day: dict[date, int] = defaultdict(int)
        overdue_total = 0
        for st in states:
            if st.next_review_at is None:
                continue
            due_local_date = as_utc(st.next_review_at).astimezone(tz).date()
            if due_local_date < today_local:
                overdue_total += 1
            elif start_day <= due_local_date < end_day_exclusive:
                scheduled_by_day[due_local_date] += 1

        completed_reviews_by_day: dict[date, int] = defaultdict(int)
        for lg in logs:
            d = as_utc(lg.reviewed_at).astimezone(tz).date()
            if start_day <= d < end_day_exclusive:
                completed_reviews_by_day[d] += 1

        completed_sessions_by_day: dict[date, int] = defaultdict(int)
        for sess in sessions:
            if sess.ended_at is not None:
                d = as_utc(sess.ended_at).astimezone(tz).date()
                if start_day <= d < end_day_exclusive:
                    completed_sessions_by_day[d] += 1

        days_out = []
        for offset in range(num_days):
            cur = start_day + timedelta(days=offset)
            wcode = _WEEKDAY_CODES[cur.weekday()]
            target = pref.daily_study_target if wcode in preferred_days else 0
            completed_rev = completed_reviews_by_day.get(cur, 0)
            overdue_here = overdue_total if cur == today_local else 0
            scheduled_here = scheduled_by_day.get(cur, 0)
            days_out.append(
                {
                    "date": cur.isoformat(),
                    "weekday": wcode,
                    "scheduled_reviews": scheduled_here,
                    "overdue_reviews": overdue_here,
                    "completed_reviews": completed_rev,
                    "completed_sessions": completed_sessions_by_day.get(cur, 0),
                    "daily_target": target,
                    "is_study_day": wcode in preferred_days,
                    "is_completed": target > 0 and completed_rev >= target,
                }
            )

        return {
            "view": view,
            "timezone": pref.timezone,
            "start_date": start_day.isoformat(),
            "end_date": (end_day_exclusive - timedelta(days=1)).isoformat(),
            "days": days_out,
        }

    def get_dashboard(
        self,
        user_id: uuid.UUID,
        *,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_utc = as_utc(now)
        pref = self.get_preferences(user_id)
        tz = resolve_timezone(pref.timezone)
        start_utc, end_utc, today_local = local_day_bounds(now_utc, pref.timezone)
        reviewed_today, _ = self._get_today_review_counts(user_id, start_utc, end_utc)
        upcoming_cutoff = end_utc + timedelta(days=7)

        rows = self.db.execute(
            select(StudyFlashcard, FlashcardReviewState)
            .outerjoin(
                FlashcardReviewState,
                (FlashcardReviewState.flashcard_id == StudyFlashcard.id)
                & (FlashcardReviewState.user_id == user_id),
            )
            .where(StudyFlashcard.user_id == user_id)
        ).all()

        overdue_count = 0
        due_today_count = 0
        new_count = 0
        learning_count = 0
        review_count = 0
        total_scheduled = 0
        upcoming_7_days = 0
        course_stats: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "course_name": "General",
                "total_cards": 0,
                "due_count": 0,
                "overdue_count": 0,
                "new_count": 0,
            }
        )

        for card, st in rows:
            cname = card.course_name or "General"
            c_bucket = course_stats[cname]
            c_bucket["course_name"] = cname
            c_bucket["total_cards"] += 1

            lstate = st.learning_state if st is not None else "new"
            if lstate == "new" or st is None:
                new_count += 1
                c_bucket["new_count"] += 1
                continue

            if lstate in ("learning", "relearning"):
                learning_count += 1
            elif lstate == "review":
                review_count += 1

            if st.next_review_at is not None:
                total_scheduled += 1
                due_at = as_utc(st.next_review_at)
                if due_at < start_utc:
                    overdue_count += 1
                    c_bucket["overdue_count"] += 1
                    c_bucket["due_count"] += 1
                elif due_at < end_utc:
                    due_today_count += 1
                    c_bucket["due_count"] += 1
                elif due_at < upcoming_cutoff:
                    upcoming_7_days += 1

        # Logs for progress & recent activity
        all_logs = list(
            self.db.scalars(
                select(FlashcardReviewLog)
                .where(FlashcardReviewLog.user_id == user_id)
                .order_by(FlashcardReviewLog.reviewed_at.desc())
            )
        )
        total_reviews = len(all_logs)
        good_easy_reviews = sum(1 for lg in all_logs if lg.rating in ("good", "easy"))
        recall_pct = round((good_easy_reviews / total_reviews) * 100.0, 1) if total_reviews else 0.0

        # Active study days & streak
        active_dates = {as_utc(lg.reviewed_at).astimezone(tz).date() for lg in all_logs}
        streak = 0
        cursor = today_local if today_local in active_dates else today_local - timedelta(days=1)
        while cursor in active_dates:
            streak += 1
            cursor = cursor - timedelta(days=1)

        completed_sessions = int(
            self.db.scalar(
                select(func.count(StudySession.id)).where(
                    StudySession.user_id == user_id,
                    StudySession.status == "completed",
                )
            )
            or 0
        )

        # Recent activity with flashcard prompt snippet
        recent_logs = all_logs[:10]
        card_map: dict[uuid.UUID, StudyFlashcard] = {
            card.id: card for card, _ in rows
        }
        recent_activity = [
            {
                "id": lg.id,
                "flashcard_id": lg.flashcard_id,
                "prompt": card_map[lg.flashcard_id].prompt if lg.flashcard_id in card_map else "",
                "course_name": (
                    card_map[lg.flashcard_id].course_name if lg.flashcard_id in card_map else None
                ),
                "topic": card_map[lg.flashcard_id].topic if lg.flashcard_id in card_map else None,
                "rating": lg.rating,
                "new_state": lg.new_state,
                "new_interval_days": lg.new_interval_days,
                "reviewed_at": as_utc(lg.reviewed_at),
            }
            for lg in recent_logs
        ]

        weak_evals = self.get_weak_topics(user_id, now=now_utc)
        weak_topics = [e for e in weak_evals if e.is_weak]

        local_now = now_utc.astimezone(tz)
        quiet = _in_quiet_hours(local_now, pref.quiet_hours_start, pref.quiet_hours_end)
        reminder_msg: str | None = None
        if pref.reminders_enabled and not quiet and (overdue_count + due_today_count) > 0:
            reminder_msg = (
                f"You have {overdue_count} overdue and {due_today_count} due flashcards today."
            )

        target_completion = (
            min(100.0, round((reviewed_today / pref.daily_study_target) * 100.0, 1))
            if pref.daily_study_target > 0
            else 0.0
        )

        return {
            "due_today": due_today_count,
            "overdue_cards": overdue_count,
            "new_cards": new_count,
            "learning_cards": learning_count,
            "review_cards": review_count,
            "total_scheduled": total_scheduled,
            "reviews_completed_today": reviewed_today,
            "upcoming_7_days": upcoming_7_days,
            "course_load": sorted(
                course_stats.values(),
                key=lambda x: (-x["overdue_count"], -x["due_count"], x["course_name"]),
            ),
            "weak_topics": [e.__dict__ for e in weak_topics[:10]],
            "recent_activity": recent_activity,
            "in_app_reminder": reminder_msg,
            "progress": {
                "show_streaks": pref.show_streaks,
                "consecutive_active_days": streak if pref.show_streaks else None,
                "total_completed_sessions": completed_sessions,
                "total_cards_reviewed": total_reviews,
                "correct_recall_percent": recall_pct,
                "daily_target": pref.daily_study_target,
                "daily_target_completion_percent": target_completion,
                "metric_definitions": {
                    "correct_recall_percent": (
                        "Percentage of logged flashcard reviews rated Good or Easy "
                        "(raw review accuracy, not a scientific measurement of long-term memory)."
                    ),
                    "consecutive_active_days": (
                        "Consecutive local calendar days with at least one logged flashcard review."
                    ),
                    "daily_target_completion_percent": (
                        "Reviews completed today divided by your configured daily study target."
                    ),
                },
            },
        }
