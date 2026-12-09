"""Lecture database model representing an individual video in a source."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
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
    from app.db.models.analysis import LectureAnalysis
    from app.db.models.notes import NotesDocument
    from app.db.models.processing_job import ProcessingJob
    from app.db.models.source import Source
    from app.db.models.transcript import Transcript


class Lecture(TimestampMixin, Base):
    """Individual YouTube lecture within a submitted Source."""

    __tablename__ = "lectures"
    __table_args__ = (
        UniqueConstraint("source_id", "youtube_video_id", name="uq_lectures_source_video"),
        Index("ix_lectures_source_id_position", "source_id", "playlist_position"),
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
    youtube_video_id: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    channel_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    original_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    playlist_position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    availability_status: Mapped[str] = mapped_column(
        String(32), default="available", nullable=False
    )
    processing_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    uploaded_audio_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    source: Mapped[Source] = relationship(back_populates="lectures")
    transcript: Mapped[Transcript | None] = relationship(
        back_populates="lecture",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="lecture",
        cascade="all, delete-orphan",
    )
    analyses: Mapped[list[LectureAnalysis]] = relationship(
        back_populates="lecture",
        cascade="all, delete-orphan",
        order_by="LectureAnalysis.analysis_version",
    )
    notes_documents: Mapped[list[NotesDocument]] = relationship(
        back_populates="lecture",
        cascade="all, delete-orphan",
        order_by="NotesDocument.created_at",
    )
