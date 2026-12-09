from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_validator

from app.schemas.chat import CitationSchema


class CitedSection(BaseModel):
    """Evidence-backed summary section with verified page-level citations."""

    summary: str
    citations: list[CitationSchema] = Field(default_factory=list)
    insufficient_evidence: bool = False


class PaperCompareRequest(BaseModel):
    """Request payload for comparing two or more uploaded papers."""

    paper_ids: list[uuid.UUID] = Field(min_length=2)
    focus: str | None = Field(default=None, max_length=500)

    @field_validator("paper_ids")
    @classmethod
    def validate_unique_papers(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        seen: set[uuid.UUID] = set()
        unique: list[uuid.UUID] = []
        for pid in value:
            if pid not in seen:
                seen.add(pid)
                unique.append(pid)
        if len(unique) < 2:
            raise ValueError("Select at least two distinct papers to compare.")
        return unique


class PaperComparisonMatrixEntry(BaseModel):
    """Structured per-paper dimensions inside a comparison matrix."""

    paper_id: uuid.UUID
    paper_title: str
    authors: list[str] | None = None
    research_objectives: CitedSection
    methodologies: CitedSection
    datasets: CitedSection
    findings: CitedSection
    limitations: CitedSection


class ComparativePoint(BaseModel):
    """Cross-paper similarity or difference backed by verified page citations."""

    point: str
    citations: list[CitationSchema]


class PaperComparisonResponse(BaseModel):
    """Structured comparison across multiple research papers."""

    analysis_id: uuid.UUID
    workspace_id: uuid.UUID
    papers: list[PaperComparisonMatrixEntry]
    similarities: list[ComparativePoint]
    differences: list[ComparativePoint]
    citations: list[CitationSchema]
    insufficient_evidence: bool
    evidence_assessment: str
    created_at: datetime


class GapDiscoveryRequest(BaseModel):
    """Request payload for workspace-scoped research gap discovery."""

    paper_ids: list[uuid.UUID] | None = None
    focus: str | None = Field(default=None, max_length=500)

    @field_validator("paper_ids")
    @classmethod
    def deduplicate_paper_ids(
        cls, value: list[uuid.UUID] | None
    ) -> list[uuid.UUID] | None:
        if value is None:
            return None
        seen: set[uuid.UUID] = set()
        unique: list[uuid.UUID] = []
        for pid in value:
            if pid not in seen:
                seen.add(pid)
                unique.append(pid)
        return unique or None


class EvidenceObservation(BaseModel):
    """Factual pattern extracted directly from uploaded paper chunks."""

    kind: Literal["extracted_evidence"] = "extracted_evidence"
    statement: str
    citations: list[CitationSchema]


class ResearchHypothesis(BaseModel):
    """AI-generated research gap or future direction clearly separated from evidence."""

    kind: Literal["ai_generated_hypothesis"] = "ai_generated_hypothesis"
    hypothesis: str
    rationale: str
    supporting_evidence_citations: list[CitationSchema] = Field(default_factory=list)
    scope_note: str


class ExtractedEvidenceSection(BaseModel):
    """Verified evidence observations grounded in the uploaded collection."""

    repeatedly_studied_areas: list[EvidenceObservation] = Field(default_factory=list)
    methodological_limitations: list[EvidenceObservation] = Field(default_factory=list)
    conflicting_findings: list[EvidenceObservation] = Field(default_factory=list)


class AIHypothesesSection(BaseModel):
    """AI-generated hypotheses scoped strictly to the uploaded workspace collection."""

    underexplored_topics: list[ResearchHypothesis] = Field(default_factory=list)
    potential_future_directions: list[ResearchHypothesis] = Field(default_factory=list)


class GapDiscoveryResponse(BaseModel):
    """Research gap analysis distinguishing extracted evidence from AI hypotheses."""

    analysis_id: uuid.UUID
    workspace_id: uuid.UUID
    paper_ids_analyzed: list[uuid.UUID]
    collection_scope_notice: str
    extracted_evidence: ExtractedEvidenceSection
    ai_hypotheses: AIHypothesesSection
    citations: list[CitationSchema]
    insufficient_evidence: bool
    evidence_assessment: str
    created_at: datetime


class PaperInsightGenerateRequest(BaseModel):
    """Options for generating or refreshing structured paper insights."""

    force_refresh: bool = False


class PaperInsightResponse(BaseModel):
    """Stored structured summary for a single paper."""

    id: uuid.UUID
    paper_id: uuid.UUID
    workspace_id: uuid.UUID
    paper_title: str
    authors: list[str] | None = None
    research_problem: CitedSection
    objectives: CitedSection
    methodology: CitedSection
    key_findings: CitedSection
    limitations: CitedSection
    future_work: CitedSection
    citations: list[CitationSchema]
    insufficient_evidence: bool
    model_name: str | None = None
    created_at: datetime
    updated_at: datetime
