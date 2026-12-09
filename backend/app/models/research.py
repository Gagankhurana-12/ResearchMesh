from datetime import datetime, timezone
import uuid
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class PaperInsight(TimestampMixin, Base):
    """Persisted structured insight summary for a completed paper."""

    __tablename__ = "paper_insights"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    paper_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("papers.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    research_problem: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    objectives: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    methodology: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    key_findings: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    limitations: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    future_work: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    insufficient_evidence: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)


class ResearchAnalysis(Base):
    """Persisted multi-paper comparison or gap discovery analysis output."""

    __tablename__ = "research_analyses"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    analysis_type: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False
    )
    paper_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
