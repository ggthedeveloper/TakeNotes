"""Database models for Phase RAG-7 study materials, flashcards, quizzes, and sessions."""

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
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now

if TYPE_CHECKING:
    from app.db.models.user import User


class StudyMaterial(TimestampMixin, Base):
    """Persisted source-grounded summary, flashcard deck, or quiz owned by one user."""

    __tablename__ = "study_materials"
    __table_args__ = (
        Index("ix_study_materials_user_type", "user_id", "material_type"),
        Index("ix_study_materials_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    material_type: Mapped[str] = mapped_column(String(32), nullable=False)
    summary_style: Mapped[str | None] = mapped_column(String(48), nullable=True)
    detail_level: Mapped[str] = mapped_column(String(24), default="standard", nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    course_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    lecture_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    content_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    citations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    insufficient_evidence: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    missing_information: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str] = mapped_column(String(64), default="mock", nullable=False)
    model: Mapped[str] = mapped_column(String(128), default="mock-lecture-v1", nullable=False)
    is_external_provider: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )

    user: Mapped[User] = relationship()
    flashcards: Mapped[list[StudyFlashcard]] = relationship(
        back_populates="material",
        cascade="all, delete-orphan",
        order_by="StudyFlashcard.sequence_number",
    )
    quiz_questions: Mapped[list[StudyQuizQuestion]] = relationship(
        back_populates="material",
        cascade="all, delete-orphan",
        order_by="StudyQuizQuestion.sequence_number",
    )
    sessions: Mapped[list[StudySession]] = relationship(
        back_populates="material",
        cascade="all, delete-orphan",
        order_by="StudySession.created_at.desc()",
    )


class StudyFlashcard(TimestampMixin, Base):
    """Citation-backed flashcard belonging to a StudyMaterial."""

    __tablename__ = "study_flashcards"
    __table_args__ = (
        Index("ix_study_flashcards_mat_seq", "material_id", "sequence_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_materials.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    card_type: Mapped[str] = mapped_column(String(32), default="qa", nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    difficulty: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    course_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lecture_title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    citations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    mastery_status: Mapped[str] = mapped_column(String(24), default="new", nullable=False)
    is_bookmarked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    material: Mapped[StudyMaterial] = relationship(back_populates="flashcards")
    user: Mapped[User] = relationship()


class StudyQuizQuestion(TimestampMixin, Base):
    """Citation-backed quiz question belonging to a StudyMaterial."""

    __tablename__ = "study_quiz_questions"
    __table_args__ = (
        Index("ix_study_quiz_questions_mat_seq", "material_id", "sequence_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_materials.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    question_type: Mapped[str] = mapped_column(String(32), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    options_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    correct_answer_json: Mapped[str] = mapped_column(Text, nullable=False)
    expected_concepts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    citations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    material: Mapped[StudyMaterial] = relationship(back_populates="quiz_questions")
    user: Mapped[User] = relationship()


class StudySession(TimestampMixin, Base):
    """Tracks a student's active or completed flashcard/quiz study session."""

    __tablename__ = "study_sessions"
    __table_args__ = (
        Index("ix_study_sessions_user_updated", "user_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_materials.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    session_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="in_progress", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    incorrect_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    user: Mapped[User] = relationship()
    material: Mapped[StudyMaterial] = relationship(back_populates="sessions")
    responses: Mapped[list[StudySessionResponse]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="StudySessionResponse.created_at",
    )


class StudySessionResponse(TimestampMixin, Base):
    """Individual graded or skipped answer inside a StudySession."""

    __tablename__ = "study_session_responses"
    __table_args__ = (
        Index("ix_study_session_responses_session", "session_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_quiz_questions.id", ondelete="CASCADE"),
        nullable=True,
    )
    flashcard_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_flashcards.id", ondelete="CASCADE"),
        nullable=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    submitted_answer_json: Mapped[str] = mapped_column(Text, default="null", nullable=False)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_skipped: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    feedback_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    missing_concepts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    citations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    grading_method: Mapped[str] = mapped_column(
        String(32), default="deterministic", nullable=False
    )

    session: Mapped[StudySession] = relationship(back_populates="responses")
    user: Mapped[User] = relationship()
