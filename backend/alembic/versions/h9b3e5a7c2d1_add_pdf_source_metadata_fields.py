"""Add PDF source metadata fields (file_sha256, document_filename, page_count).

Revision ID: h9b3e5a7c2d1
Revises: g8a2d4f6e1b9
Create Date: 2026-12-15 04:02:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "h9b3e5a7c2d1"
down_revision: str | None = "g8a2d4f6e1b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sources", sa.Column("file_sha256", sa.String(length=64), nullable=True))
    op.add_column("sources", sa.Column("document_filename", sa.String(length=300), nullable=True))
    op.add_column("sources", sa.Column("page_count", sa.Integer(), nullable=True))
    op.create_index("ix_sources_file_sha256", "sources", ["file_sha256"], unique=False)
    op.create_index(
        "ix_sources_user_file_sha256",
        "sources",
        ["user_id", "file_sha256"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_sources_user_file_sha256", table_name="sources")
    op.drop_index("ix_sources_file_sha256", table_name="sources")
    op.drop_column("sources", "page_count")
    op.drop_column("sources", "document_filename")
    op.drop_column("sources", "file_sha256")
