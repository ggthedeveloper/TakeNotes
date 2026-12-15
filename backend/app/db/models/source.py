"""Source database model for YouTube videos and playlists."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analysis import PlaylistAnalysis
    from app.db.models.lecture import Lecture
    from app.db.models.notes import NotesDocument
    from app.db.models.processing_job import ProcessingJob
    from app.db.models.project import Project
    from app.db.models.user import User


class Source(TimestampMixin, Base):
    """Submitted YouTube video or playlist source owned by a user."""

    __tablename__ = "sources"
    __table_args__ = (
        Index("ix_sources_user_id_created_at", "user_id", "created_at"),
        Index("ix_sources_user_video", "user_id", "youtube_video_id"),
        Index("ix_sources_user_playlist", "user_id", "youtube_playlist_id"),
        Index("ix_sources_user_file_sha256", "user_id", "file_sha256"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    youtube_video_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    youtube_playlist_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    channel_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    total_videos: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    file_sha256: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    document_filename: Mapped[str | None] = mapped_column(String(300), nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    user: Mapped[User] = relationship(back_populates="sources")
    project: Mapped[Project | None] = relationship(back_populates="sources")
    lectures: Mapped[list[Lecture]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        order_by="Lecture.playlist_position",
        lazy="selectin",
    )
    jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    playlist_analyses: Mapped[list[PlaylistAnalysis]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        order_by="PlaylistAnalysis.analysis_version",
    )
    notes_documents: Mapped[list[NotesDocument]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        order_by="NotesDocument.created_at",
    )
