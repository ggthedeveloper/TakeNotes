"""User database model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.ai_provider_configuration import AIProviderConfiguration
    from app.db.models.analysis import LectureAnalysis, PlaylistAnalysis
    from app.db.models.export import DocumentExport
    from app.db.models.handwriting import (
        HandwritingJob,
        HandwritingProfile,
        HandwrittenRender,
    )
    from app.db.models.notes import NotesDocument, NotesGenerationJob
    from app.db.models.processing_job import ProcessingJob
    from app.db.models.project import Project
    from app.db.models.source import Source


class User(TimestampMixin, Base):
    """Platform user account."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    preferred_language: Mapped[str] = mapped_column(
        String(32), default="en", server_default="en", nullable=False
    )
    onboarding_status: Mapped[str] = mapped_column(
        String(32), default="not_started", server_default="not_started", nullable=False
    )
    onboarding_step: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    projects: Mapped[list[Project]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    provider_configurations: Mapped[list[AIProviderConfiguration]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    sources: Mapped[list[Source]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    processing_jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    lecture_analyses: Mapped[list[LectureAnalysis]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    playlist_analyses: Mapped[list[PlaylistAnalysis]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    notes_documents: Mapped[list[NotesDocument]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    notes_generation_jobs: Mapped[list[NotesGenerationJob]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    handwriting_profiles: Mapped[list[HandwritingProfile]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    handwriting_jobs: Mapped[list[HandwritingJob]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    handwritten_renders: Mapped[list[HandwrittenRender]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    document_exports: Mapped[list[DocumentExport]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
