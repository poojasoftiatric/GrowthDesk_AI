"""Add soft-delete support for campaigns and creators to preserve historical metrics.

Revision ID: 0002_soft_delete
Revises: 0001_initial_schema
Create Date: 2026-12-17 16:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_soft_delete"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_campaigns_deleted_at", "campaigns", ["deleted_at"], unique=False)

    op.add_column("creators", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_creators_deleted_at", "creators", ["deleted_at"], unique=False)

    op.drop_constraint("uq_creator_workspace_handle", "creators", type_="unique")
    op.create_index(
        "uq_creator_workspace_handle_active",
        "creators",
        ["workspace_id", "handle"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_creator_workspace_handle_active", table_name="creators")
    op.create_unique_constraint("uq_creator_workspace_handle", "creators", ["workspace_id", "handle"])

    op.drop_index("ix_creators_deleted_at", table_name="creators")
    op.drop_column("creators", "deleted_at")

    op.drop_index("ix_campaigns_deleted_at", table_name="campaigns")
    op.drop_column("campaigns", "deleted_at")
