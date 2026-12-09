"""Add Phase 8.2 onboarding and demo fields

Revision ID: 8c2f41a9e3b0
Revises: 650e0e99af6b
Create Date: 2026-12-08 20:50:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8c2f41a9e3b0"
down_revision: Union[str, Sequence[str], None] = "650e0e99af6b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "preferred_language",
                sa.String(length=32),
                server_default="en",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "onboarding_status",
                sa.String(length=32),
                server_default="not_started",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "onboarding_step",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "onboarding_completed_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_demo",
                sa.Boolean(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "demo_key",
                sa.String(length=64),
                nullable=True,
            )
        )
        batch_op.create_index(
            "ix_projects_user_demo_key",
            ["user_id", "demo_key"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_index("ix_projects_user_demo_key")
        batch_op.drop_column("demo_key")
        batch_op.drop_column("is_demo")

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("onboarding_completed_at")
        batch_op.drop_column("onboarding_step")
        batch_op.drop_column("onboarding_status")
        batch_op.drop_column("preferred_language")
