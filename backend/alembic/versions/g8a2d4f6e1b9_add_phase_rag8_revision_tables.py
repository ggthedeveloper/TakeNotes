"""Add Phase RAG-8 spaced repetition and study preference tables.

Revision ID: g8a2d4f6e1b9
Revises: f3c1a8e4b9d2
Create Date: 2026-12-15 00:08:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "g8a2d4f6e1b9"
down_revision = "f3c1a8e4b9d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "flashcard_review_states",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "flashcard_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("study_flashcards.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("learning_state", sa.String(length=24), nullable=False, server_default="new"),
        sa.Column("review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consecutive_correct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lapse_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ease_factor", sa.Float(), nullable=False, server_default="2.5"),
        sa.Column("interval_days", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("last_rating", sa.String(length=16), nullable=True),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_client_review_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "flashcard_id", name="uq_flashcard_review_user_card"),
    )
    op.create_index(
        "ix_flashcard_review_states_user_id", "flashcard_review_states", ["user_id"]
    )
    op.create_index(
        "ix_flashcard_review_states_flashcard_id", "flashcard_review_states", ["flashcard_id"]
    )
    op.create_index(
        "ix_flashcard_review_user_due", "flashcard_review_states", ["user_id", "next_review_at"]
    )
    op.create_index(
        "ix_flashcard_review_user_state", "flashcard_review_states", ["user_id", "learning_state"]
    )

    op.create_table(
        "flashcard_review_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "flashcard_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("study_flashcards.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("study_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("client_review_id", sa.String(length=128), nullable=True),
        sa.Column("rating", sa.String(length=16), nullable=False),
        sa.Column("previous_state", sa.String(length=24), nullable=False),
        sa.Column("new_state", sa.String(length=24), nullable=False),
        sa.Column("previous_interval_days", sa.Float(), nullable=False),
        sa.Column("new_interval_days", sa.Float(), nullable=False),
        sa.Column("previous_ease_factor", sa.Float(), nullable=False),
        sa.Column("new_ease_factor", sa.Float(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_for_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "client_review_id", name="uq_review_log_user_client_id"),
    )
    op.create_index("ix_flashcard_review_logs_user_id", "flashcard_review_logs", ["user_id"])
    op.create_index(
        "ix_flashcard_review_logs_flashcard_id", "flashcard_review_logs", ["flashcard_id"]
    )
    op.create_index(
        "ix_review_log_user_time", "flashcard_review_logs", ["user_id", "reviewed_at"]
    )
    op.create_index(
        "ix_review_log_user_card", "flashcard_review_logs", ["user_id", "flashcard_id"]
    )

    op.create_table(
        "study_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("daily_review_limit", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("daily_new_limit", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("daily_study_target", sa.Integer(), nullable=False, server_default="20"),
        sa.Column(
            "preferred_study_days_json",
            sa.Text(),
            nullable=False,
            server_default='["mon","tue","wed","thu","fri","sat","sun"]',
        ),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("quiet_hours_start", sa.String(length=8), nullable=True),
        sa.Column("quiet_hours_end", sa.String(length=8), nullable=True),
        sa.Column("max_interval_days", sa.Integer(), nullable=False, server_default="365"),
        sa.Column("show_streaks", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("reminders_enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_study_preferences_user_id"),
    )
    op.create_index("ix_study_preferences_user_id", "study_preferences", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_study_preferences_user_id", table_name="study_preferences")
    op.drop_table("study_preferences")

    op.drop_index("ix_review_log_user_card", table_name="flashcard_review_logs")
    op.drop_index("ix_review_log_user_time", table_name="flashcard_review_logs")
    op.drop_index("ix_flashcard_review_logs_flashcard_id", table_name="flashcard_review_logs")
    op.drop_index("ix_flashcard_review_logs_user_id", table_name="flashcard_review_logs")
    op.drop_table("flashcard_review_logs")

    op.drop_index("ix_flashcard_review_user_state", table_name="flashcard_review_states")
    op.drop_index("ix_flashcard_review_user_due", table_name="flashcard_review_states")
    op.drop_index("ix_flashcard_review_states_flashcard_id", table_name="flashcard_review_states")
    op.drop_index("ix_flashcard_review_states_user_id", table_name="flashcard_review_states")
    op.drop_table("flashcard_review_states")
