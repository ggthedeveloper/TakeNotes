"""Phase 3 database models: LectureAnalysis, AnalysisChunk, and PlaylistAnalysis."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now

if TYPE_CHECKING:
    from app.db.models.lecture import Lecture
    from app.db.models.source import Source
    from app.db.models.user import User


class LectureAnalysis(TimestampMixin, Base):
    """Versioned structured educational understanding for a single lecture."""

    __tablename__ = "lecture_analyses"
    __table_args__ = (
        UniqueConstraint(
            "lecture_id",
            "analysis_version",
            name="uq_lecture_analyses_lecture_version",
        ),
        Index("ix_lecture_analyses_lecture_created", "lecture_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    lecture_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lectures.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    output_language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    analysis_depth: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)
    analysis_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    config_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    structured_output: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    token_usage: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lecture: Mapped[Lecture] = relationship(back_populates="analyses")
    user: Mapped[User] = relationship(back_populates="lecture_analyses")
    chunks: Mapped[list[AnalysisChunk]] = relationship(
        back_populates="analysis",
        cascade="all, delete-orphan",
        order_by="AnalysisChunk.sequence_number",
        lazy="selectin",
    )


class AnalysisChunk(Base):
    """Intermediate chunk-level analysis result persisted for traceability and caching."""

    __tablename__ = "analysis_chunks"
    __table_args__ = (
        UniqueConstraint("analysis_id", "sequence_number", name="uq_analysis_chunks_seq"),
        Index("ix_analysis_chunks_analysis_seq", "analysis_id", "sequence_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lecture_analyses.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    segment_ids: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    processing_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    structured_output: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    analysis: Mapped[LectureAnalysis] = relationship(back_populates="chunks")


class PlaylistAnalysis(TimestampMixin, Base):
    """Cross-lecture structured understanding for a playlist Source."""

    __tablename__ = "playlist_analyses"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "analysis_version",
            name="uq_playlist_analyses_source_version",
        ),
        Index("ix_playlist_analyses_source_created", "source_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    output_language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    analysis_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    structured_output: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    token_usage: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[Source] = relationship(back_populates="playlist_analyses")
    user: Mapped[User] = relationship(back_populates="playlist_analyses")
