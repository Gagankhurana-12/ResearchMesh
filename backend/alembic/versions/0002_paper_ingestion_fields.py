"""Add paper ingestion, storage, deduplication, and processing status fields.

Revision ID: 0002_paper_ingestion_fields
Revises: 0001_initial_schema
Create Date: 2026-12-09 19:52:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_paper_ingestion_fields"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("papers", sa.Column("file_sha256", sa.String(length=64), nullable=True))
    op.add_column(
        "papers",
        sa.Column(
            "storage_backend",
            sa.String(length=32),
            nullable=False,
            server_default="local",
        ),
    )
    op.add_column(
        "papers", sa.Column("storage_key", sa.String(length=1000), nullable=True)
    )
    op.add_column(
        "papers",
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "papers", sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index("ix_papers_file_sha256", "papers", ["file_sha256"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_papers_file_sha256", table_name="papers")
    op.drop_column("papers", "processed_at")
    op.drop_column("papers", "chunk_count")
    op.drop_column("papers", "storage_key")
    op.drop_column("papers", "storage_backend")
    op.drop_column("papers", "file_sha256")
