"""Add Stage 3A knowledge document extraction metadata and private extracted text storage.

Revision ID: 0003_knowledge_ingestion
Revises: 0002_soft_delete
Create Date: 2026-12-17 16:50:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003_knowledge_ingestion"
down_revision: str | None = "0002_soft_delete"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_documents",
        sa.Column("original_filename", sa.String(length=255), nullable=False, server_default=""),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.add_column("knowledge_documents", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column(
        "knowledge_documents",
        sa.Column("extracted_char_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("extraction_error_code", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_knowledge_documents_deleted_at", "knowledge_documents", ["deleted_at"], unique=False)
    op.create_index("ix_knowledge_documents_status", "knowledge_documents", ["status"], unique=False)

    op.create_table(
        "knowledge_document_texts",
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["knowledge_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id"),
    )
    op.create_index(
        "ix_knowledge_document_texts_workspace_id",
        "knowledge_document_texts",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_document_texts_workspace_id", table_name="knowledge_document_texts")
    op.drop_table("knowledge_document_texts")

    op.drop_index("ix_knowledge_documents_status", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_documents_deleted_at", table_name="knowledge_documents")
    op.drop_column("knowledge_documents", "deleted_at")
    op.drop_column("knowledge_documents", "processed_at")
    op.drop_column("knowledge_documents", "extraction_error_code")
    op.drop_column("knowledge_documents", "extracted_char_count")
    op.drop_column("knowledge_documents", "page_count")
    op.drop_column("knowledge_documents", "file_size_bytes")
    op.drop_column("knowledge_documents", "original_filename")
