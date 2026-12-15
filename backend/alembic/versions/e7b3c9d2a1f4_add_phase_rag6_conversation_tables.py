"""Add Phase RAG-6 multi-turn conversation, message, and citation tables

Revision ID: e7b3c9d2a1f4
Revises: d4a8e2b1c9f0
Create Date: 2026-12-14 23:22:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7b3c9d2a1f4"
down_revision: str | Sequence[str] | None = "d4a8e2b1c9f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rag_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("course_ids_json", sa.Text(), nullable=False),
        sa.Column("lecture_ids_json", sa.Text(), nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("summary_up_to_seq", sa.Integer(), nullable=False),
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
    )
    op.create_index("ix_rag_conversations_user_id", "rag_conversations", ["user_id"])
    op.create_index(
        "ix_rag_conversations_user_updated", "rag_conversations", ["user_id", "updated_at"]
    )
    op.create_index("ix_rag_conversations_user_status", "rag_conversations", ["user_id", "status"])

    op.create_table(
        "rag_conversation_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("grounded_claims_json", sa.Text(), nullable=False),
        sa.Column("explanatory_notes", sa.Text(), nullable=False),
        sa.Column("insufficient_evidence", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("missing_information", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("is_external_provider", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("token_usage_json", sa.Text(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["rag_conversations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id", "sequence_number", name="uq_rag_conv_messages_conv_seq"
        ),
    )
    op.create_index(
        "ix_rag_conversation_messages_conversation_id",
        "rag_conversation_messages",
        ["conversation_id"],
    )
    op.create_index(
        "ix_rag_conversation_messages_user_id", "rag_conversation_messages", ["user_id"]
    )
    op.create_index(
        "ix_rag_conv_messages_conv_seq",
        "rag_conversation_messages",
        ["conversation_id", "sequence_number"],
    )

    op.create_table(
        "rag_message_citations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("citation_id", sa.String(length=32), nullable=False),
        sa.Column("citation_origin", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=True),
        sa.Column("chunk_id", sa.Uuid(), nullable=True),
        sa.Column("chunk_key", sa.String(length=128), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=True),
        sa.Column("course_name", sa.String(length=200), nullable=True),
        sa.Column("lecture_id", sa.Uuid(), nullable=True),
        sa.Column("lecture_title", sa.String(length=300), nullable=False),
        sa.Column("timestamp_label", sa.String(length=64), nullable=False),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("start_char_offset", sa.Integer(), nullable=False),
        sa.Column("end_char_offset", sa.Integer(), nullable=False),
        sa.Column("transcript_excerpt", sa.Text(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["message_id"], ["rag_conversation_messages.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["rag_conversations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", "citation_id", name="uq_rag_msg_citations_msg_cid"),
    )
    op.create_index(
        "ix_rag_message_citations_message_id", "rag_message_citations", ["message_id"]
    )
    op.create_index("ix_rag_message_citations_user_id", "rag_message_citations", ["user_id"])
    op.create_index("ix_rag_msg_citations_conv_id", "rag_message_citations", ["conversation_id"])
    op.create_index("ix_rag_msg_citations_source_id", "rag_message_citations", ["source_id"])


def downgrade() -> None:
    op.drop_index("ix_rag_msg_citations_source_id", table_name="rag_message_citations")
    op.drop_index("ix_rag_msg_citations_conv_id", table_name="rag_message_citations")
    op.drop_index("ix_rag_message_citations_user_id", table_name="rag_message_citations")
    op.drop_index("ix_rag_message_citations_message_id", table_name="rag_message_citations")
    op.drop_table("rag_message_citations")

    op.drop_index("ix_rag_conv_messages_conv_seq", table_name="rag_conversation_messages")
    op.drop_index("ix_rag_conversation_messages_user_id", table_name="rag_conversation_messages")
    op.drop_index(
        "ix_rag_conversation_messages_conversation_id", table_name="rag_conversation_messages"
    )
    op.drop_table("rag_conversation_messages")

    op.drop_index("ix_rag_conversations_user_status", table_name="rag_conversations")
    op.drop_index("ix_rag_conversations_user_updated", table_name="rag_conversations")
    op.drop_index("ix_rag_conversations_user_id", table_name="rag_conversations")
    op.drop_table("rag_conversations")
