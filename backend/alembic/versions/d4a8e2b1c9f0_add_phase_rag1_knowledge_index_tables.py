"""Add Phase RAG-1 knowledge index, chunks, embeddings, and FTS5 tables

Revision ID: d4a8e2b1c9f0
Revises: 8c2f41a9e3b0
Create Date: 2026-12-14 22:20:30.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4a8e2b1c9f0"
down_revision: str | Sequence[str] | None = "8c2f41a9e3b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "retrieval_indexes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("index_version", sa.Integer(), nullable=False),
        sa.Column("chunking_config_version", sa.String(length=32), nullable=False),
        sa.Column("embedding_provider", sa.String(length=64), nullable=False),
        sa.Column("embedding_model", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("last_indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "embedding_provider",
            "embedding_model",
            "chunking_config_version",
            name="uq_retrieval_indexes_user_config",
        ),
    )
    op.create_index("ix_retrieval_indexes_user_id", "retrieval_indexes", ["user_id"])
    op.create_index("ix_retrieval_indexes_user_status", "retrieval_indexes", ["user_id", "status"])

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("index_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("lecture_id", sa.Uuid(), nullable=False),
        sa.Column("transcript_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_key", sa.String(length=128), nullable=False),
        sa.Column("chunking_config_version", sa.String(length=32), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("start_segment_seq", sa.Integer(), nullable=False),
        sa.Column("end_segment_seq", sa.Integer(), nullable=False),
        sa.Column("start_char_offset", sa.Integer(), nullable=False),
        sa.Column("end_char_offset", sa.Integer(), nullable=False),
        sa.Column("segment_ids_json", sa.Text(), nullable=False),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("transcript_sha256", sa.String(length=64), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["index_id"], ["retrieval_indexes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lecture_id"], ["lectures.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transcript_id"], ["transcripts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "index_id",
            "lecture_id",
            "chunking_config_version",
            "sequence_number",
            name="uq_knowledge_chunks_idx_lec_ver_seq",
        ),
    )
    op.create_index("ix_knowledge_chunks_index_id", "knowledge_chunks", ["index_id"])
    op.create_index("ix_knowledge_chunks_user_id", "knowledge_chunks", ["user_id"])
    op.create_index("ix_knowledge_chunks_project_id", "knowledge_chunks", ["project_id"])
    op.create_index("ix_knowledge_chunks_source_id", "knowledge_chunks", ["source_id"])
    op.create_index("ix_knowledge_chunks_lecture_id", "knowledge_chunks", ["lecture_id"])
    op.create_index("ix_knowledge_chunks_transcript_id", "knowledge_chunks", ["transcript_id"])
    op.create_index("ix_knowledge_chunks_chunk_key", "knowledge_chunks", ["chunk_key"])
    op.create_index(
        "ix_knowledge_chunks_user_project_active",
        "knowledge_chunks",
        ["user_id", "project_id", "is_active"],
    )
    op.create_index(
        "ix_knowledge_chunks_lecture_seq",
        "knowledge_chunks",
        ["lecture_id", "sequence_number"],
    )
    op.create_index(
        "ix_knowledge_chunks_index_lecture",
        "knowledge_chunks",
        ["index_id", "lecture_id"],
    )

    op.create_table(
        "embedding_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("index_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("vector_dtype", sa.String(length=16), nullable=False),
        sa.Column("is_normalized", sa.Boolean(), server_default="1", nullable=False),
        sa.Column("vector_blob", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["chunk_id"], ["knowledge_chunks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["index_id"], ["retrieval_indexes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chunk_id"),
    )
    op.create_index("ix_embedding_records_chunk_id", "embedding_records", ["chunk_id"])
    op.create_index("ix_embedding_records_index_id", "embedding_records", ["index_id"])
    op.create_index("ix_embedding_records_user_id", "embedding_records", ["user_id"])
    op.create_index("ix_embedding_records_user_index", "embedding_records", ["user_id", "index_id"])

    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute(
            sa.text(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    index_id UNINDEXED,
                    user_id UNINDEXED,
                    project_id UNINDEXED,
                    lecture_id UNINDEXED,
                    language UNINDEXED,
                    content,
                    tokenize='unicode61 remove_diacritics 0'
                )
                """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER IF NOT EXISTS trg_knowledge_chunks_ad
                AFTER DELETE ON knowledge_chunks
                BEGIN
                    DELETE FROM knowledge_chunks_fts WHERE chunk_id = old.id;
                END
                """
            )
        )
        op.execute(
            sa.text(
                """
                CREATE TRIGGER IF NOT EXISTS trg_knowledge_chunks_au
                AFTER UPDATE OF is_active ON knowledge_chunks
                WHEN new.is_active = 0
                BEGIN
                    DELETE FROM knowledge_chunks_fts WHERE chunk_id = old.id;
                END
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.execute(sa.text("DROP TRIGGER IF EXISTS trg_knowledge_chunks_au"))
        op.execute(sa.text("DROP TRIGGER IF EXISTS trg_knowledge_chunks_ad"))
        op.execute(sa.text("DROP TABLE IF EXISTS knowledge_chunks_fts"))

    op.drop_index("ix_embedding_records_user_index", table_name="embedding_records")
    op.drop_index("ix_embedding_records_user_id", table_name="embedding_records")
    op.drop_index("ix_embedding_records_index_id", table_name="embedding_records")
    op.drop_index("ix_embedding_records_chunk_id", table_name="embedding_records")
    op.drop_table("embedding_records")

    op.drop_index("ix_knowledge_chunks_index_lecture", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_lecture_seq", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_user_project_active", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_chunk_key", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_transcript_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_lecture_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_source_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_project_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_user_id", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_index_id", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")

    op.drop_index("ix_retrieval_indexes_user_status", table_name="retrieval_indexes")
    op.drop_index("ix_retrieval_indexes_user_id", table_name="retrieval_indexes")
    op.drop_table("retrieval_indexes")
