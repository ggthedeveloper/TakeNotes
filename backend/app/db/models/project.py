"""Project database model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.source import Source
    from app.db.models.user import User


class Project(TimestampMixin, Base):
    """TakeNotes workspace project owned by a user."""

    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_user_id_created_at", "user_id", "created_at"),
        Index("ix_projects_user_demo_key", "user_id", "demo_key"),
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
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    source_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    is_demo: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    demo_key: Mapped[str | None] = mapped_column(String(64), nullable=True)

    user: Mapped[User] = relationship(back_populates="projects")
    sources: Mapped[list[Source]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
