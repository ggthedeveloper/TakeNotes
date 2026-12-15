"""Add Phase RAG-7 study materials, flashcards, quizzes, and sessions tables

Revision ID: f3c1a8e4b9d2
Revises: e7b3c9d2a1f4
Create Date: 2026-12-14 23:38:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3c1a8e4b9d2"
down_revision: str | Sequence[str] | None = "e7b3c9d2a1f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "study_materials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("material_type", sa.String(length=32), nullable=False),
        sa.Column("summary_style", sa.String(length=48), nullable=True),
        sa.Column("detail_level", sa.String(length=24), nullable=False),
        sa.Column("language", sa.String(length=32), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=True),
        sa.Column("course_ids_json", sa.Text(), nullable=False),
        sa.Column("lecture_ids_json", sa.Text(), nullable=False),
        sa.Column("content_json", sa.Text(), nullable=False),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("insufficient_evidence", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("missing_information", sa.Text(), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("is_external_provider", sa.Boolean(), server_default="0", nullable=False),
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
    op.create_index("ix_study_materials_user_id", "study_materials", ["user_id"])
    op.create_index(
        "ix_study_materials_user_type", "study_materials", ["user_id", "material_type"]
    )
    op.create_index("ix_study_materials_user_updated", "study_materials", ["user_id", "updated_at"])

    op.create_table(
        "study_flashcards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("card_type", sa.String(length=32), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=True),
        sa.Column("difficulty", sa.String(length=24), nullable=False),
        sa.Column("course_name", sa.String(length=200), nullable=True),
        sa.Column("lecture_title", sa.String(length=300), nullable=True),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("mastery_status", sa.String(length=24), nullable=False),
        sa.Column("is_bookmarked", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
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
        sa.ForeignKeyConstraint(["material_id"], ["study_materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_flashcards_material_id", "study_flashcards", ["material_id"])
    op.create_index("ix_study_flashcards_user_id", "study_flashcards", ["user_id"])
    op.create_index(
        "ix_study_flashcards_mat_seq", "study_flashcards", ["material_id", "sequence_number"]
    )

    op.create_table(
        "study_quiz_questions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("question_type", sa.String(length=32), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("options_json", sa.Text(), nullable=False),
        sa.Column("correct_answer_json", sa.Text(), nullable=False),
        sa.Column("expected_concepts_json", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(length=24), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=True),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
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
        sa.ForeignKeyConstraint(["material_id"], ["study_materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_quiz_questions_material_id", "study_quiz_questions", ["material_id"])
    op.create_index("ix_study_quiz_questions_user_id", "study_quiz_questions", ["user_id"])
    op.create_index(
        "ix_study_quiz_questions_mat_seq",
        "study_quiz_questions",
        ["material_id", "sequence_number"],
    )

    op.create_table(
        "study_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("session_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempted_count", sa.Integer(), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False),
        sa.Column("incorrect_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("score_percent", sa.Float(), nullable=False),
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
        sa.ForeignKeyConstraint(["material_id"], ["study_materials.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_sessions_user_id", "study_sessions", ["user_id"])
    op.create_index("ix_study_sessions_material_id", "study_sessions", ["material_id"])
    op.create_index("ix_study_sessions_user_updated", "study_sessions", ["user_id", "updated_at"])

    op.create_table(
        "study_session_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=True),
        sa.Column("flashcard_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_answer_json", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("is_skipped", sa.Boolean(), server_default="0", nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("feedback_text", sa.Text(), nullable=False),
        sa.Column("missing_concepts_json", sa.Text(), nullable=False),
        sa.Column("citations_json", sa.Text(), nullable=False),
        sa.Column("grading_method", sa.String(length=32), nullable=False),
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
        sa.ForeignKeyConstraint(["flashcard_id"], ["study_flashcards.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["question_id"], ["study_quiz_questions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["study_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_session_responses_user_id", "study_session_responses", ["user_id"])
    op.create_index(
        "ix_study_session_responses_session", "study_session_responses", ["session_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_study_session_responses_session", table_name="study_session_responses")
    op.drop_index("ix_study_session_responses_user_id", table_name="study_session_responses")
    op.drop_table("study_session_responses")

    op.drop_index("ix_study_sessions_user_updated", table_name="study_sessions")
    op.drop_index("ix_study_sessions_material_id", table_name="study_sessions")
    op.drop_index("ix_study_sessions_user_id", table_name="study_sessions")
    op.drop_table("study_sessions")

    op.drop_index("ix_study_quiz_questions_mat_seq", table_name="study_quiz_questions")
    op.drop_index("ix_study_quiz_questions_user_id", table_name="study_quiz_questions")
    op.drop_index("ix_study_quiz_questions_material_id", table_name="study_quiz_questions")
    op.drop_table("study_quiz_questions")

    op.drop_index("ix_study_flashcards_mat_seq", table_name="study_flashcards")
    op.drop_index("ix_study_flashcards_user_id", table_name="study_flashcards")
    op.drop_index("ix_study_flashcards_material_id", table_name="study_flashcards")
    op.drop_table("study_flashcards")

    op.drop_index("ix_study_materials_user_updated", table_name="study_materials")
    op.drop_index("ix_study_materials_user_type", table_name="study_materials")
    op.drop_index("ix_study_materials_user_id", table_name="study_materials")
    op.drop_table("study_materials")
