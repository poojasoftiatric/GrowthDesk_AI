"""Add user registration fields (first_name, last_name, mobile_number) and case-insensitive email uniqueness.

Revision ID: 0005_user_registration
Revises: 0004_content_tasks
Create Date: 2026-12-18 13:50:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_user_registration"
down_revision: str | None = "0004_content_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("first_name", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("last_name", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("mobile_number", sa.String(length=32), nullable=True))

    # Safely normalize existing emails when no case-insensitive collision exists,
    # and trim full_name without fabricating first/last name splits for legacy users.
    op.execute(
        sa.text(
            """
            UPDATE users AS u
            SET email = lower(btrim(u.email))
            WHERE u.email <> lower(btrim(u.email))
              AND NOT EXISTS (
                SELECT 1
                FROM users AS other
                WHERE other.id <> u.id
                  AND lower(btrim(other.email)) = lower(btrim(u.email))
              )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE users
            SET full_name = btrim(full_name)
            WHERE full_name <> btrim(full_name)
            """
        )
    )

    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)


def downgrade() -> None:
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_column("users", "mobile_number")
    op.drop_column("users", "last_name")
    op.drop_column("users", "first_name")
