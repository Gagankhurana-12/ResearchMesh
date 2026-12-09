"""Add evidence_metadata JSON column to messages.

Revision ID: 0003_message_evidence_metadata
Revises: 0002_paper_ingestion_fields
Create Date: 2026-12-09 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_message_evidence_metadata"
down_revision: Union[str, Sequence[str], None] = "0002_paper_ingestion_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("evidence_metadata", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("messages", "evidence_metadata")
