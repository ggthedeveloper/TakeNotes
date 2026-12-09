"""Phase 5 database models for Handwriting Profiles, Glyphs, Versions, Jobs, and Renders."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, utc_now

if TYPE_CHECKING:
    from app.db.models.notes import NotesDocument
    from app.db.models.user import User


class HandwritingProfile(TimestampMixin, Base):
    """User-created personalized handwriting profile and generated font artifact."""

    __tablename__ = "handwriting_profiles"
    __table_args__ = (Index("ix_hw_profiles_user_created", "user_id", "created_at"),)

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
    profile_name: Mapped[str] = mapped_column(String(160), nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    font_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    generation_status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    glyph_coverage: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    preview_image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    current_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User] = relationship(back_populates="handwriting_profiles")
    glyphs: Mapped[list[HandwritingGlyph]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="HandwritingGlyph.created_at",
    )
    versions: Mapped[list[HandwritingProfileVersion]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="HandwritingProfileVersion.version_number",
    )
    jobs: Mapped[list[HandwritingJob]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="HandwritingJob.created_at",
    )
    renders: Mapped[list[HandwrittenRender]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
    )


class HandwritingGlyph(Base):
    """Extracted and user-verified handwriting glyph image linked to a profile."""

    __tablename__ = "handwriting_glyphs"
    __table_args__ = (Index("ix_hw_glyphs_profile_char", "profile_id", "character"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("handwriting_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character: Mapped[str] = mapped_column(String(16), nullable=False)
    variant_index: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    glyph_file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    bbox: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    profile: Mapped[HandwritingProfile] = relationship(back_populates="glyphs")


class HandwritingProfileVersion(Base):
    """Immutable version snapshot of a compiled custom handwriting TTF font."""

    __tablename__ = "handwriting_profile_versions"
    __table_args__ = (
        UniqueConstraint(
            "profile_id",
            "version_number",
            name="uq_hw_profile_versions_prof_ver",
        ),
        Index("ix_hw_profile_versions_prof_ver", "profile_id", "version_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("handwriting_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    font_file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    glyph_coverage: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    preview_image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    profile: Mapped[HandwritingProfile] = relationship(back_populates="versions")


class HandwrittenRender(TimestampMixin, Base):
    """Persisted multi-page handwritten render of a Phase 4 NotesDocument."""

    __tablename__ = "handwritten_renders"
    __table_args__ = (Index("ix_hw_renders_user_doc", "user_id", "document_id"),)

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
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("handwriting_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    font_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    render_config: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    page_files: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    pdf_file: Mapped[str | None] = mapped_column(String(500), nullable=True)
    svg_files: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    fallback_report: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="handwritten_renders")
    document: Mapped[NotesDocument] = relationship()
    profile: Mapped[HandwritingProfile | None] = relationship(back_populates="renders")


class HandwritingJob(TimestampMixin, Base):
    """Tracks asynchronous Phase 5 sample segmentation, font compilation, and page rendering."""

    __tablename__ = "handwriting_jobs"
    __table_args__ = (Index("ix_hw_jobs_user_created", "user_id", "created_at"),)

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
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("handwriting_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("notes_documents.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    render_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("handwritten_renders.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(32), default="in_process_fallback", nullable=False
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=dict,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="handwriting_jobs")
    profile: Mapped[HandwritingProfile | None] = relationship(back_populates="jobs")
