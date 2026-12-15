"""Deterministic simplified SM-2 spaced repetition scheduler for Phase RAG-8."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ReviewRating = Literal["again", "hard", "good", "easy"]
LearningState = Literal["new", "learning", "review", "relearning"]

DEFAULT_EASE_FACTOR = 2.5
MIN_EASE_FACTOR = 1.3
MAX_EASE_FACTOR = 3.2


def as_utc(dt: datetime | None) -> datetime:
    """Normalize naive or aware datetimes to timezone-aware UTC."""
    if dt is None:
        return datetime.now(UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def resolve_timezone(tz_name: str | None) -> ZoneInfo:
    """Resolve an IANA timezone safely, falling back to UTC."""
    if not tz_name:
        return ZoneInfo("UTC")
    try:
        return ZoneInfo(tz_name.strip())
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def local_day_bounds(
    now_utc: datetime, tz_name: str | None = "UTC"
) -> tuple[datetime, datetime, date]:
    """Return (start_of_local_day_utc, end_of_local_day_utc, local_date)."""
    tz = resolve_timezone(tz_name)
    local_dt = as_utc(now_utc).astimezone(tz)
    local_date = local_dt.date()
    start_local = datetime(local_date.year, local_date.month, local_date.day, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(UTC), end_local.astimezone(UTC), local_date


@dataclass(frozen=True)
class ReviewScheduleInput:
    learning_state: LearningState
    review_count: int
    consecutive_correct: int
    lapse_count: int
    ease_factor: float
    interval_days: float
    next_review_at: datetime | None
    rating: ReviewRating
    now: datetime
    max_interval_days: int = 365
    relearn_minutes: int = 10


@dataclass(frozen=True)
class ReviewScheduleOutput:
    learning_state: LearningState
    review_count: int
    consecutive_correct: int
    lapse_count: int
    ease_factor: float
    interval_days: float
    last_reviewed_at: datetime
    next_review_at: datetime
    overdue_days: float


def compute_next_schedule(inp: ReviewScheduleInput) -> ReviewScheduleOutput:
    """Compute the next review state using a deterministic simplified SM-2 algorithm."""
    now = as_utc(inp.now)
    max_cap = float(max(1, inp.max_interval_days))
    prev_state: LearningState = inp.learning_state
    ef = max(MIN_EASE_FACTOR, min(MAX_EASE_FACTOR, float(inp.ease_factor or DEFAULT_EASE_FACTOR)))
    interval = max(0.0, float(inp.interval_days or 0.0))
    consec = max(0, int(inp.consecutive_correct))
    lapses = max(0, int(inp.lapse_count))
    reviews = max(0, int(inp.review_count)) + 1

    overdue_days = 0.0
    if inp.next_review_at is not None:
        due = as_utc(inp.next_review_at)
        if now > due:
            overdue_days = round((now - due).total_seconds() / 86400.0, 4)

    if inp.rating == "again":
        new_state: LearningState = "relearning" if prev_state == "review" else "learning"
        if prev_state == "review":
            lapses += 1
        consec = 0
        ef = round(max(MIN_EASE_FACTOR, ef - 0.20), 4)
        new_interval = round(max(1, inp.relearn_minutes) / 1440.0, 6)
        next_at = now + timedelta(minutes=max(1, inp.relearn_minutes))
        return ReviewScheduleOutput(
            learning_state=new_state,
            review_count=reviews,
            consecutive_correct=consec,
            lapse_count=lapses,
            ease_factor=ef,
            interval_days=min(max_cap, new_interval),
            last_reviewed_at=now,
            next_review_at=next_at,
            overdue_days=overdue_days,
        )

    if inp.rating == "hard":
        ef = round(max(MIN_EASE_FACTOR, ef - 0.15), 4)
        if prev_state in ("new", "learning", "relearning"):
            new_state = "relearning" if prev_state == "relearning" else "learning"
            new_interval = min(max_cap, 0.5)
            next_at = now + timedelta(hours=12)
        else:
            new_state = "review"
            consec += 1
            effective_base = max(1.0, interval + (overdue_days * 0.25))
            new_interval = min(max_cap, round(max(1.0, effective_base * 1.2), 2))
            next_at = now + timedelta(seconds=round(new_interval * 86400))
        return ReviewScheduleOutput(
            learning_state=new_state,
            review_count=reviews,
            consecutive_correct=consec,
            lapse_count=lapses,
            ease_factor=ef,
            interval_days=new_interval,
            last_reviewed_at=now,
            next_review_at=next_at,
            overdue_days=overdue_days,
        )

    if inp.rating == "good":
        consec += 1
        if prev_state in ("new", "learning", "relearning"):
            if consec == 1:
                new_state = "learning"
                new_interval = min(max_cap, 1.0)
            else:
                new_state = "review"
                new_interval = min(max_cap, 3.0)
        else:
            new_state = "review"
            if interval < 1.0:
                new_interval = min(max_cap, 1.0)
            elif interval < 3.0 and consec == 2:
                new_interval = min(max_cap, 6.0)
            else:
                effective_base = interval + (overdue_days * 0.5)
                new_interval = min(max_cap, round(max(1.0, effective_base * ef), 2))
        next_at = now + timedelta(seconds=round(new_interval * 86400))
        return ReviewScheduleOutput(
            learning_state=new_state,
            review_count=reviews,
            consecutive_correct=consec,
            lapse_count=lapses,
            ease_factor=ef,
            interval_days=new_interval,
            last_reviewed_at=now,
            next_review_at=next_at,
            overdue_days=overdue_days,
        )

    # rating == "easy"
    consec += 1
    ef = round(min(MAX_EASE_FACTOR, ef + 0.15), 4)
    new_state = "review"
    if prev_state in ("new", "learning", "relearning"):
        new_interval = min(max_cap, 4.0)
    else:
        effective_base = max(1.0, interval + overdue_days)
        new_interval = min(max_cap, round(max(4.0, effective_base * ef * 1.3), 2))
    next_at = now + timedelta(seconds=round(new_interval * 86400))
    return ReviewScheduleOutput(
        learning_state=new_state,
        review_count=reviews,
        consecutive_correct=consec,
        lapse_count=lapses,
        ease_factor=ef,
        interval_days=new_interval,
        last_reviewed_at=now,
        next_review_at=next_at,
        overdue_days=overdue_days,
    )
