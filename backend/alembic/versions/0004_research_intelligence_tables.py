"""Add paper_insights and research_analyses tables.

Revision ID: 0004_research_intelligence_tables
Revises: 0003_message_evidence_metadata
Create Date: 2026-12-09 20:05:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_research_intelligence_tables"
down_revision: Union[str, Sequence[str], None] = "0003_message_evidence_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "paper_insights",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("paper_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("research_problem", sa.JSON(), nullable=False),
        sa.Column("objectives", sa.JSON(), nullable=False),
        sa.Column("methodology", sa.JSON(), nullable=False),
        sa.Column("key_findings", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("future_work", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column(
            "insufficient_evidence",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["paper_id"], ["papers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_paper_insights_paper_id", "paper_insights", ["paper_id"], unique=True
    )
    op.create_index(
        "ix_paper_insights_workspace_id",
        "paper_insights",
        ["workspace_id"],
        unique=False,
    )

    op.create_table(
        "research_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("analysis_type", sa.String(length=32), nullable=False),
        sa.Column("paper_ids", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_research_analyses_analysis_type",
        "research_analyses",
        ["analysis_type"],
        unique=False,
    )
    op.create_index(
        "ix_research_analyses_workspace_id",
        "research_analyses",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_research_analyses_workspace_id", table_name="research_analyses")
    op.drop_index("ix_research_analyses_analysis_type", table_name="research_analyses")
    op.drop_table("research_analyses")

    op.drop_index("ix_paper_insights_workspace_id", table_name="paper_insights")
    op.drop_index("ix_paper_insights_paper_id", table_name="paper_insights")
    op.drop_table("paper_insights")
