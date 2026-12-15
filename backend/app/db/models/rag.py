"""Database models for Phase RAG-1 knowledge chunks, embeddings, and index lifecycle."""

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
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.lecture import Lecture
    from app.db.models.project import Project
    from app.db.models.source import Source
    from app.db.models.transcript import Transcript
    from app.db.models.user import User


class RetrievalIndex(TimestampMixin, Base):
    """Per-user retrieval index metadata and build status."""

    __tablename__ = "retrieval_indexes"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "embedding_provider",
            "embedding_model",
            "chunking_config_version",
            name="uq_retrieval_indexes_user_config",
        ),
        Index("ix_retrieval_indexes_user_status", "user_id", "status"),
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
    index_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    chunking_config_version: Mapped[str] = mapped_column(
        String(32), default="rag_chunk_v1", nullable=False
    )
    embedding_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), default="1", nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_indexed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship()
    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="retrieval_index",
        cascade="all, delete-orphan",
    )


class KnowledgeChunk(TimestampMixin, Base):
    """Versioned, timestamped knowledge chunk traced to original TranscriptSegments."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint(
            "index_id",
            "lecture_id",
            "chunking_config_version",
            "sequence_number",
            name="uq_knowledge_chunks_idx_lec_ver_seq",
        ),
        Index("ix_knowledge_chunks_user_project_active", "user_id", "project_id", "is_active"),
        Index("ix_knowledge_chunks_lecture_seq", "lecture_id", "sequence_number"),
        Index("ix_knowledge_chunks_index_lecture", "index_id", "lecture_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    index_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retrieval_indexes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    lecture_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("lectures.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    transcript_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    chunk_key: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    chunking_config_version: Mapped[str] = mapped_column(String(32), nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    start_segment_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    end_segment_seq: Mapped[int] = mapped_column(Integer, nullable=False)
    start_char_offset: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    end_char_offset: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    segment_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    transcript_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )

    retrieval_index: Mapped[RetrievalIndex] = relationship(back_populates="chunks")
    user: Mapped[User] = relationship()
    project: Mapped[Project | None] = relationship()
    source: Mapped[Source] = relationship()
    lecture: Mapped[Lecture] = relationship()
    transcript: Mapped[Transcript] = relationship()
    embedding: Mapped[EmbeddingRecord | None] = relationship(
        back_populates="chunk",
        uselist=False,
        cascade="all, delete-orphan",
    )


class EmbeddingRecord(TimestampMixin, Base):
    """Dense float32 vector BLOB stored alongside model/version metadata."""

    __tablename__ = "embedding_records"
    __table_args__ = (
        Index("ix_embedding_records_user_index", "user_id", "index_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_chunks.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    index_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("retrieval_indexes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_dtype: Mapped[str] = mapped_column(String(16), default="float32", nullable=False)
    is_normalized: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )
    vector_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    chunk: Mapped[KnowledgeChunk] = relationship(back_populates="embedding")
    retrieval_index: Mapped[RetrievalIndex] = relationship()
    user: Mapped[User] = relationship()


class RAGConversation(TimestampMixin, Base):
    """Persistent multi-turn academic conversation owned by one user."""

    __tablename__ = "rag_conversations"
    __table_args__ = (
        Index("ix_rag_conversations_user_updated", "user_id", "updated_at"),
        Index("ix_rag_conversations_user_status", "user_id", "status"),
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
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    course_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    lecture_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_up_to_seq: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    user: Mapped[User] = relationship()
    messages: Mapped[list[RAGConversationMessage]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="RAGConversationMessage.sequence_number",
    )


class RAGConversationMessage(TimestampMixin, Base):
    """Single student or assistant turn inside a RAGConversation."""

    __tablename__ = "rag_conversation_messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "sequence_number",
            name="uq_rag_conv_messages_conv_seq",
        ),
        Index("ix_rag_conv_messages_conv_seq", "conversation_id", "sequence_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rag_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    grounded_claims_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    explanatory_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    insufficient_evidence: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    missing_information: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(64), default="verified", nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_external_provider: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    token_usage_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    conversation: Mapped[RAGConversation] = relationship(back_populates="messages")
    user: Mapped[User] = relationship()
    citations: Mapped[list[RAGMessageCitation]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="RAGMessageCitation.citation_id",
    )


class RAGMessageCitation(TimestampMixin, Base):
    """Persisted citation provenance bound to an assistant conversation message."""

    __tablename__ = "rag_message_citations"
    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "citation_id",
            name="uq_rag_msg_citations_msg_cid",
        ),
        Index("ix_rag_msg_citations_conv_id", "conversation_id"),
        Index("ix_rag_msg_citations_source_id", "source_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rag_conversation_messages.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rag_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    citation_id: Mapped[str] = mapped_column(String(32), nullable=False)
    citation_origin: Mapped[str] = mapped_column(
        String(32), default="current_retrieval", nullable=False
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    chunk_key: Mapped[str] = mapped_column(String(128), nullable=False)
    course_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    course_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lecture_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    lecture_title: Mapped[str] = mapped_column(String(300), nullable=False)
    timestamp_label: Mapped[str] = mapped_column(String(64), nullable=False)
    start_time: Mapped[float] = mapped_column(Float, nullable=False)
    end_time: Mapped[float] = mapped_column(Float, nullable=False)
    start_char_offset: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    end_char_offset: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    transcript_excerpt: Mapped[str] = mapped_column(Text, nullable=False)

    message: Mapped[RAGConversationMessage] = relationship(back_populates="citations")
    user: Mapped[User] = relationship()
