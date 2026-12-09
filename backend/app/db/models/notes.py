"""Phase 4 database models: NotesDocument, NotesGenerationJob, and NotesDocumentVersion."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    DateTime,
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
    from app.db.models.analysis import LectureAnalysis
    from app.db.models.lecture import Lecture
    from app.db.models.source import Source
    from app.db.models.user import User


class NotesDocument(TimestampMixin, Base):
    """Editable, versioned educational notes document for a lecture or playlist."""

    __tablename__ = "notes_documents"
    __table_args__ = (
        Index("ix_notes_documents_user_created", "user_id", "created_at"),
        Index("ix_notes_documents_lecture_created", "lecture_id", "created_at"),
        Index("ix_notes_documents_source_created", "source_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    lecture_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lectures.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lecture_analyses.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    generation_mode: Mapped[str] = mapped_column(String(32), default="professor", nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    document_content: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    coverage_report: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    user: Mapped[User] = relationship(back_populates="notes_documents")
    lecture: Mapped[Lecture | None] = relationship(back_populates="notes_documents")
    source: Mapped[Source | None] = relationship(back_populates="notes_documents")
    analysis: Mapped[LectureAnalysis | None] = relationship()
    versions: Mapped[list[NotesDocumentVersion]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="NotesDocumentVersion.version_number",
    )
    jobs: Mapped[list[NotesGenerationJob]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="NotesGenerationJob.created_at",
    )


class NotesDocumentVersion(Base):
    """Immutable snapshot of each generated or user-edited notes version."""

    __tablename__ = "notes_document_versions"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_notes_document_versions_doc_ver",
        ),
        Index("ix_notes_document_versions_doc_ver", "document_id", "version_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("notes_documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    change_summary: Mapped[str] = mapped_column(String(200), default="Generated", nullable=False)
    document_content: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
    )
    coverage_report: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    document: Mapped[NotesDocument] = relationship(back_populates="versions")


class NotesGenerationJob(TimestampMixin, Base):
    """Tracks asynchronous Phase 4 notes generation and coverage validation jobs."""

    __tablename__ = "notes_generation_jobs"
    __table_args__ = (
        Index("ix_notes_gen_jobs_user_created", "user_id", "created_at"),
        Index("ix_notes_gen_jobs_dedup_status", "dedup_key", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("notes_documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    dedup_key: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    execution_mode: Mapped[str] = mapped_column(
        String(32), default="in_process_fallback", nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_usage: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="notes_generation_jobs")
    document: Mapped[NotesDocument] = relationship(back_populates="jobs")
