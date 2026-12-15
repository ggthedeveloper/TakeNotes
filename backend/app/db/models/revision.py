"""Database models for Phase RAG-8 spaced repetition, review logs, and study preferences."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.study import StudyFlashcard, StudySession
    from app.db.models.user import User


class FlashcardReviewState(TimestampMixin, Base):
    """Per-user spaced repetition scheduling state for an existing StudyFlashcard."""

    __tablename__ = "flashcard_review_states"
    __table_args__ = (
        UniqueConstraint("user_id", "flashcard_id", name="uq_flashcard_review_user_card"),
        Index("ix_flashcard_review_user_due", "user_id", "next_review_at"),
        Index("ix_flashcard_review_user_state", "user_id", "learning_state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    flashcard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_flashcards.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    learning_state: Mapped[str] = mapped_column(String(24), default="new", nullable=False)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    consecutive_correct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lapse_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    interval_days: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_rating: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_client_review_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    user: Mapped[User] = relationship()
    flashcard: Mapped[StudyFlashcard] = relationship()


class FlashcardReviewLog(TimestampMixin, Base):
    """Append-only audit log of spaced repetition reviews for history, streaks, and weak topics."""

    __tablename__ = "flashcard_review_logs"
    __table_args__ = (
        UniqueConstraint("user_id", "client_review_id", name="uq_review_log_user_client_id"),
        Index("ix_review_log_user_time", "user_id", "reviewed_at"),
        Index("ix_review_log_user_card", "user_id", "flashcard_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    flashcard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_flashcards.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    client_review_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rating: Mapped[str] = mapped_column(String(16), nullable=False)
    previous_state: Mapped[str] = mapped_column(String(24), nullable=False)
    new_state: Mapped[str] = mapped_column(String(24), nullable=False)
    previous_interval_days: Mapped[float] = mapped_column(Float, nullable=False)
    new_interval_days: Mapped[float] = mapped_column(Float, nullable=False)
    previous_ease_factor: Mapped[float] = mapped_column(Float, nullable=False)
    new_ease_factor: Mapped[float] = mapped_column(Float, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_for_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped[User] = relationship()
    flashcard: Mapped[StudyFlashcard] = relationship()
    session: Mapped[StudySession | None] = relationship()


class StudyPreference(TimestampMixin, Base):
    """Per-user revision scheduling limits, timezone, streak visibility, and local reminders."""

    __tablename__ = "study_preferences"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    daily_review_limit: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    daily_new_limit: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    daily_study_target: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    preferred_study_days_json: Mapped[str] = mapped_column(
        Text, default='["mon","tue","wed","thu","fri","sat","sun"]', nullable=False
    )
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    quiet_hours_start: Mapped[str | None] = mapped_column(String(8), nullable=True)
    quiet_hours_end: Mapped[str | None] = mapped_column(String(8), nullable=True)
    max_interval_days: Mapped[int] = mapped_column(Integer, default=365, nullable=False)
    show_streaks: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )
    reminders_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )

    user: Mapped[User] = relationship()
