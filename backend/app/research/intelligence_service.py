from datetime import datetime, timezone
import json
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.llm.base import LLMMessage, LLMProvider
from app.llm.groq_provider import get_llm_provider
from app.models.paper import Paper, PaperStatus
from app.models.research import PaperInsight, ResearchAnalysis
from app.models.user import User
from app.models.workspace import Workspace
from app.research.citation_verifier import (
    VerifiedCitation,
    parse_llm_json,
    resolve_verified_citations,
    sanitize_global_novelty_claims,
    serialize_citations,
)
from app.retrieval.context_builder import (
    RetrievedSource,
    retrieve_balanced_paper_context,
)
from app.retrieval.embeddings import EmbeddingProvider, get_embedding_provider
from app.retrieval.vector_store import VectorStore, get_vector_store
from app.schemas.chat import CitationSchema
from app.schemas.research import (
    AIHypothesesSection,
    CitedSection,
    ComparativePoint,
    EvidenceObservation,
    ExtractedEvidenceSection,
    GapDiscoveryRequest,
    GapDiscoveryResponse,
    PaperCompareRequest,
    PaperComparisonMatrixEntry,
    PaperComparisonResponse,
    PaperInsightResponse,
    ResearchHypothesis,
)

_COMPARISON_SYSTEM_PROMPT = """You are ResearchMesh, an academic comparative analysis engine.
Compare the selected papers strictly using the provided excerpts ([S1], [S2], ...).

Rules:
1. Every factual statement for a paper MUST cite only source tags belonging to that paper.
2. Every similarity and difference MUST cite at least one source tag from the provided sources.
3. Never invent datasets, findings, limitations, page numbers, or citation identifiers.
4. If a paper lacks evidence for a dimension, set "insufficient_evidence": true for that dimension.

Return ONLY valid JSON:
{
  "papers": [
    {
      "paper_id": "uuid",
      "research_objectives": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
      "methodologies": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
      "datasets": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
      "findings": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
      "limitations": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false}
    }
  ],
  "similarities": [{"point": "...", "cited_source_ids": ["S1", "S2"]}],
  "differences": [{"point": "...", "cited_source_ids": ["S1", "S2"]}],
  "supporting_quotes": {"S1": "exact short quote"},
  "evidence_assessment": "brief summary of comparison coverage"
}"""

_GAP_SYSTEM_PROMPT = """You are ResearchMesh, an academic research gap analysis assistant.
Analyze ONLY the uploaded papers represented in the provided excerpts ([S1], [S2], ...).

CRITICAL RULES:
1. Distinguish strictly between:
   - "extracted_evidence": factual patterns directly observed in the excerpts (every item MUST cite valid source tags).
   - "ai_hypotheses": AI-generated research hypotheses about underexplored topics or future directions within THIS uploaded collection.
2. NEVER claim a topic or gap is globally novel or never studied anywhere in the world; scope all observations strictly to the uploaded workspace collection.
3. Never fabricate citations, page numbers, or findings.

Return ONLY valid JSON:
{
  "extracted_evidence": {
    "repeatedly_studied_areas": [{"statement": "...", "cited_source_ids": ["S1"]}],
    "methodological_limitations": [{"statement": "...", "cited_source_ids": ["S1"]}],
    "conflicting_findings": [{"statement": "...", "cited_source_ids": ["S1", "S2"]}]
  },
  "ai_hypotheses": {
    "underexplored_topics": [{"hypothesis": "...", "rationale": "...", "cited_source_ids": ["S1"]}],
    "potential_future_directions": [{"hypothesis": "...", "rationale": "...", "cited_source_ids": ["S1"]}]
  },
  "supporting_quotes": {"S1": "exact short quote"},
  "evidence_assessment": "brief summary of evidence coverage across the uploaded papers"
}"""

_INSIGHTS_SYSTEM_PROMPT = """You are ResearchMesh, an academic paper summarization engine.
Summarize the single paper strictly using the provided excerpts ([S1], [S2], ...).

Rules:
1. Every section MUST cite only source tags present in the provided excerpts.
2. Never invent findings, limitations, future work, or citation identifiers.
3. If an excerpt does not cover a section, set "insufficient_evidence": true for that section.

Return ONLY valid JSON:
{
  "research_problem": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
  "objectives": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
  "methodology": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
  "key_findings": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
  "limitations": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
  "future_work": {"summary": "...", "cited_source_ids": ["S1"], "insufficient_evidence": false},
  "supporting_quotes": {"S1": "exact short quote"}
}"""

_COLLECTION_SCOPE_NOTICE = (
    "Analysis is strictly scoped to the {count} uploaded paper(s) in this workspace "
    "and does not establish global novelty across external published literature."
)
_HYPOTHESIS_SCOPE_NOTE = (
    "AI-generated hypothesis scoped to the analyzed workspace collection; "
    "verify against broader external literature before claiming global novelty."
)


def _load_completed_papers(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    paper_ids: list[uuid.UUID] | None,
) -> list[Paper]:
    if paper_ids:
        papers = list(
            db.scalars(
                select(Paper).where(
                    Paper.workspace_id == workspace_id,
                    Paper.id.in_(paper_ids),
                )
            ).all()
        )
        by_id = {p.id: p for p in papers}
        if len(by_id) != len(paper_ids):
            raise NotFoundError(
                "One or more selected papers were not found in this workspace."
            )
        ordered = [by_id[pid] for pid in paper_ids]
        incomplete = [p.title for p in ordered if p.status != PaperStatus.COMPLETED.value]
        if incomplete:
            raise ConflictError(
                "All selected papers must complete ingestion before analysis.",
                details={"incomplete_papers": incomplete},
            )
        return ordered

    return list(
        db.scalars(
            select(Paper)
            .where(
                Paper.workspace_id == workspace_id,
                Paper.status == PaperStatus.COMPLETED.value,
            )
            .order_by(Paper.created_at.desc())
        ).all()
    )


def _to_citation_schemas(citations: list[VerifiedCitation]) -> list[CitationSchema]:
    return [CitationSchema.model_validate(item) for item in serialize_citations(citations)]


def _collect_unique_citations(
    citation_groups: list[list[CitationSchema]],
) -> list[CitationSchema]:
    seen: set[tuple[str, uuid.UUID]] = set()
    unique: list[CitationSchema] = []
    for group in citation_groups:
        for item in group:
            key = (item.source_tag, item.chunk_id)
            if key not in seen:
                seen.add(key)
                unique.append(item)
    return unique


def _verify_cited_section(
    raw_section: object,
    source_map: dict[str, RetrievedSource],
    raw_quotes: dict[str, Any],
    *,
    allowed_paper_id: uuid.UUID | None = None,
) -> CitedSection:
    if not isinstance(raw_section, dict):
        return CitedSection(
            summary="Insufficient verified evidence in retrieved pages for this section.",
            citations=[],
            insufficient_evidence=True,
        )

    summary = str(raw_section.get("summary") or "").strip()
    model_insufficient = bool(raw_section.get("insufficient_evidence", False))
    verified, _ = resolve_verified_citations(
        raw_section.get("cited_source_ids"),
        source_map,
        raw_quotes=raw_quotes,
        allowed_paper_id=allowed_paper_id,
    )

    if not verified or model_insufficient:
        if not verified:
            return CitedSection(
                summary=(
                    "Insufficient verified evidence in retrieved pages to support this section."
                ),
                citations=[],
                insufficient_evidence=True,
            )
        return CitedSection(
            summary=summary or "Limited evidence retrieved for this section.",
            citations=_to_citation_schemas(verified),
            insufficient_evidence=True,
        )

    return CitedSection(
        summary=summary,
        citations=_to_citation_schemas(verified),
        insufficient_evidence=False,
    )


def _verify_comparative_points(
    raw_points: object,
    source_map: dict[str, RetrievedSource],
    raw_quotes: dict[str, Any],
) -> list[ComparativePoint]:
    if not isinstance(raw_points, list):
        return []

    verified_points: list[ComparativePoint] = []
    for item in raw_points:
        if not isinstance(item, dict):
            continue
        point_text = str(item.get("point") or "").strip()
        if not point_text:
            continue
        citations, _ = resolve_verified_citations(
            item.get("cited_source_ids"), source_map, raw_quotes=raw_quotes
        )
        if not citations:
            continue
        verified_points.append(
            ComparativePoint(
                point=point_text,
                citations=_to_citation_schemas(citations),
            )
        )
    return verified_points


def compare_papers(
    db: Session,
    *,
    workspace: Workspace,
    user: User,
    payload: PaperCompareRequest,
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: VectorStore | None = None,
    llm_provider: LLMProvider | None = None,
    settings: Settings | None = None,
) -> PaperComparisonResponse:
    """Compare two or more completed papers with page-level verified citations."""
    resolved_settings = settings or get_settings()
    papers = _load_completed_papers(
        db, workspace_id=workspace.id, paper_ids=payload.paper_ids
    )

    resolved_embeddings = embedding_provider or get_embedding_provider(resolved_settings)
    resolved_vector_store = vector_store or get_vector_store(resolved_settings)

    query_text = (
        payload.focus
        or "research objectives methodology datasets experimental findings limitations"
    )
    assembled = retrieve_balanced_paper_context(
        db,
        workspace_id=workspace.id,
        paper_ids=[p.id for p in papers],
        query_text=query_text,
        embedding_provider=resolved_embeddings,
        vector_store=resolved_vector_store,
        per_paper_limit=4,
        max_context_tokens=resolved_settings.RAG_MAX_CONTEXT_TOKENS,
    )

    if not assembled.sources:
        empty_entries = [
            PaperComparisonMatrixEntry(
                paper_id=p.id,
                paper_title=p.title,
                authors=p.authors,
                research_objectives=CitedSection(
                    summary="Insufficient retrieved evidence.", insufficient_evidence=True
                ),
                methodologies=CitedSection(
                    summary="Insufficient retrieved evidence.", insufficient_evidence=True
                ),
                datasets=CitedSection(
                    summary="Insufficient retrieved evidence.", insufficient_evidence=True
                ),
                findings=CitedSection(
                    summary="Insufficient retrieved evidence.", insufficient_evidence=True
                ),
                limitations=CitedSection(
                    summary="Insufficient retrieved evidence.", insufficient_evidence=True
                ),
            )
            for p in papers
        ]
        response = PaperComparisonResponse(
            analysis_id=uuid.uuid4(),
            workspace_id=workspace.id,
            papers=empty_entries,
            similarities=[],
            differences=[],
            citations=[],
            insufficient_evidence=True,
            evidence_assessment="No indexed chunks were retrieved for the selected papers.",
            created_at=datetime.now(timezone.utc),
        )
        analysis = ResearchAnalysis(
            id=response.analysis_id,
            workspace_id=workspace.id,
            created_by_id=user.id,
            analysis_type="comparison",
            paper_ids=[str(p.id) for p in papers],
            result=response.model_dump(mode="json"),
        )
        db.add(analysis)
        db.commit()
        return response

    paper_manifest = "\n".join(f"- {p.title} (paper_id={p.id})" for p in papers)
    user_prompt = (
        f"Papers to Compare:\n{paper_manifest}\n\n"
        f"Comparison Focus: {query_text}\n\n"
        f"Retrieved Excerpts:\n{assembled.context_text}"
    )

    resolved_llm = llm_provider or get_llm_provider(resolved_settings)
    llm_res = resolved_llm.generate(
        [
            LLMMessage(role="system", content=_COMPARISON_SYSTEM_PROMPT),
            LLMMessage(role="user", content=user_prompt),
        ],
        temperature=0.1,
        max_tokens=1800,
        json_mode=True,
    )

    parsed = parse_llm_json(llm_res.content)
    raw_quotes = (
        parsed.get("supporting_quotes")
        if isinstance(parsed.get("supporting_quotes"), dict)
        else {}
    )

    raw_papers_by_id: dict[str, dict[str, Any]] = {}
    if isinstance(parsed.get("papers"), list):
        for item in parsed["papers"]:
            if isinstance(item, dict) and item.get("paper_id"):
                raw_papers_by_id[str(item["paper_id"])] = item

    entries: list[PaperComparisonMatrixEntry] = []
    all_citation_groups: list[list[CitationSchema]] = []

    for paper in papers:
        raw_entry = raw_papers_by_id.get(str(paper.id), {})
        objectives = _verify_cited_section(
            raw_entry.get("research_objectives"),
            assembled.source_map,
            raw_quotes,
            allowed_paper_id=paper.id,
        )
        methodologies = _verify_cited_section(
            raw_entry.get("methodologies"),
            assembled.source_map,
            raw_quotes,
            allowed_paper_id=paper.id,
        )
        datasets = _verify_cited_section(
            raw_entry.get("datasets"),
            assembled.source_map,
            raw_quotes,
            allowed_paper_id=paper.id,
        )
        findings = _verify_cited_section(
            raw_entry.get("findings"),
            assembled.source_map,
            raw_quotes,
            allowed_paper_id=paper.id,
        )
        limitations = _verify_cited_section(
            raw_entry.get("limitations"),
            assembled.source_map,
            raw_quotes,
            allowed_paper_id=paper.id,
        )
        for sec in (objectives, methodologies, datasets, findings, limitations):
            all_citation_groups.append(sec.citations)

        entries.append(
            PaperComparisonMatrixEntry(
                paper_id=paper.id,
                paper_title=paper.title,
                authors=paper.authors,
                research_objectives=objectives,
                methodologies=methodologies,
                datasets=datasets,
                findings=findings,
                limitations=limitations,
            )
        )

    similarities = _verify_comparative_points(
        parsed.get("similarities"), assembled.source_map, raw_quotes
    )
    differences = _verify_comparative_points(
        parsed.get("differences"), assembled.source_map, raw_quotes
    )
    for point in [*similarities, *differences]:
        all_citation_groups.append(point.citations)

    all_citations = _collect_unique_citations(all_citation_groups)
    insufficient = len(all_citations) == 0
    assessment = (
        str(parsed.get("evidence_assessment") or "").strip()
        or f"Comparison grounded in {len(all_citations)} verified citation(s)."
    )

    analysis_id = uuid.uuid4()
    created_at = datetime.now(timezone.utc)
    response = PaperComparisonResponse(
        analysis_id=analysis_id,
        workspace_id=workspace.id,
        papers=entries,
        similarities=similarities,
        differences=differences,
        citations=all_citations,
        insufficient_evidence=insufficient,
        evidence_assessment=assessment,
        created_at=created_at,
    )

    db.add(
        ResearchAnalysis(
            id=analysis_id,
            workspace_id=workspace.id,
            created_by_id=user.id,
            analysis_type="comparison",
            paper_ids=[str(p.id) for p in papers],
            result=response.model_dump(mode="json"),
        )
    )
    db.commit()
    return response


def _verify_evidence_observations(
    raw_items: object,
    source_map: dict[str, RetrievedSource],
    raw_quotes: dict[str, Any],
) -> list[EvidenceObservation]:
    if not isinstance(raw_items, list):
        return []
    observations: list[EvidenceObservation] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        statement = str(item.get("statement") or "").strip()
        if not statement:
            continue
        citations, _ = resolve_verified_citations(
            item.get("cited_source_ids"), source_map, raw_quotes=raw_quotes
        )
        if not citations:
            continue
        observations.append(
            EvidenceObservation(
                kind="extracted_evidence",
                statement=statement,
                citations=_to_citation_schemas(citations),
            )
        )
    return observations


def _verify_hypotheses(
    raw_items: object,
    source_map: dict[str, RetrievedSource],
    raw_quotes: dict[str, Any],
) -> list[ResearchHypothesis]:
    if not isinstance(raw_items, list):
        return []
    hypotheses: list[ResearchHypothesis] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        hyp_text = sanitize_global_novelty_claims(str(item.get("hypothesis") or "").strip())
        rationale = sanitize_global_novelty_claims(str(item.get("rationale") or "").strip())
        if not hyp_text:
            continue
        citations, _ = resolve_verified_citations(
            item.get("cited_source_ids"), source_map, raw_quotes=raw_quotes
        )
        hypotheses.append(
            ResearchHypothesis(
                kind="ai_generated_hypothesis",
                hypothesis=hyp_text,
                rationale=rationale or "Inferred from gaps within the uploaded collection.",
                supporting_evidence_citations=_to_citation_schemas(citations),
                scope_note=_HYPOTHESIS_SCOPE_NOTE,
            )
        )
    return hypotheses


def discover_research_gaps(
    db: Session,
    *,
    workspace: Workspace,
    user: User,
    payload: GapDiscoveryRequest,
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: VectorStore | None = None,
    llm_provider: LLMProvider | None = None,
    settings: Settings | None = None,
) -> GapDiscoveryResponse:
    """Analyze uploaded workspace papers and separate extracted evidence from AI hypotheses."""
    resolved_settings = settings or get_settings()
    papers = _load_completed_papers(
        db, workspace_id=workspace.id, paper_ids=payload.paper_ids
    )
    scope_notice = _COLLECTION_SCOPE_NOTICE.format(count=len(papers))

    if not papers:
        analysis_id = uuid.uuid4()
        response = GapDiscoveryResponse(
            analysis_id=analysis_id,
            workspace_id=workspace.id,
            paper_ids_analyzed=[],
            collection_scope_notice=scope_notice,
            extracted_evidence=ExtractedEvidenceSection(),
            ai_hypotheses=AIHypothesesSection(),
            citations=[],
            insufficient_evidence=True,
            evidence_assessment="No completed papers are available in this workspace yet.",
            created_at=datetime.now(timezone.utc),
        )
        db.add(
            ResearchAnalysis(
                id=analysis_id,
                workspace_id=workspace.id,
                created_by_id=user.id,
                analysis_type="gap_discovery",
                paper_ids=[],
                result=response.model_dump(mode="json"),
            )
        )
        db.commit()
        return response

    resolved_embeddings = embedding_provider or get_embedding_provider(resolved_settings)
    resolved_vector_store = vector_store or get_vector_store(resolved_settings)

    query_text = (
        payload.focus
        or "limitations open questions conflicting findings future work datasets"
    )
    assembled = retrieve_balanced_paper_context(
        db,
        workspace_id=workspace.id,
        paper_ids=[p.id for p in papers],
        query_text=query_text,
        embedding_provider=resolved_embeddings,
        vector_store=resolved_vector_store,
        per_paper_limit=3,
        max_context_tokens=resolved_settings.RAG_MAX_CONTEXT_TOKENS,
    )

    if not assembled.sources:
        analysis_id = uuid.uuid4()
        response = GapDiscoveryResponse(
            analysis_id=analysis_id,
            workspace_id=workspace.id,
            paper_ids_analyzed=[p.id for p in papers],
            collection_scope_notice=scope_notice,
            extracted_evidence=ExtractedEvidenceSection(),
            ai_hypotheses=AIHypothesesSection(),
            citations=[],
            insufficient_evidence=True,
            evidence_assessment="No indexed passages were retrieved for gap discovery.",
            created_at=datetime.now(timezone.utc),
        )
        db.add(
            ResearchAnalysis(
                id=analysis_id,
                workspace_id=workspace.id,
                created_by_id=user.id,
                analysis_type="gap_discovery",
                paper_ids=[str(p.id) for p in papers],
                result=response.model_dump(mode="json"),
            )
        )
        db.commit()
        return response

    paper_manifest = "\n".join(f"- {p.title} (paper_id={p.id})" for p in papers)
    user_prompt = (
        f"Uploaded Collection ({len(papers)} papers):\n{paper_manifest}\n\n"
        f"Focus: {query_text}\n\n"
        f"Retrieved Excerpts:\n{assembled.context_text}"
    )

    resolved_llm = llm_provider or get_llm_provider(resolved_settings)
    llm_res = resolved_llm.generate(
        [
            LLMMessage(role="system", content=_GAP_SYSTEM_PROMPT),
            LLMMessage(role="user", content=user_prompt),
        ],
        temperature=0.15,
        max_tokens=1800,
        json_mode=True,
    )

    parsed = parse_llm_json(llm_res.content)
    raw_quotes = (
        parsed.get("supporting_quotes")
        if isinstance(parsed.get("supporting_quotes"), dict)
        else {}
    )
    raw_evidence = (
        parsed.get("extracted_evidence")
        if isinstance(parsed.get("extracted_evidence"), dict)
        else {}
    )
    raw_hypotheses = (
        parsed.get("ai_hypotheses")
        if isinstance(parsed.get("ai_hypotheses"), dict)
        else {}
    )

    repeated = _verify_evidence_observations(
        raw_evidence.get("repeatedly_studied_areas"), assembled.source_map, raw_quotes
    )
    limitations = _verify_evidence_observations(
        raw_evidence.get("methodological_limitations"), assembled.source_map, raw_quotes
    )
    conflicts = _verify_evidence_observations(
        raw_evidence.get("conflicting_findings"), assembled.source_map, raw_quotes
    )

    underexplored = _verify_hypotheses(
        raw_hypotheses.get("underexplored_topics"), assembled.source_map, raw_quotes
    )
    future_dirs = _verify_hypotheses(
        raw_hypotheses.get("potential_future_directions"),
        assembled.source_map,
        raw_quotes,
    )

    all_citations = _collect_unique_citations(
        [
            *[obs.citations for obs in repeated],
            *[obs.citations for obs in limitations],
            *[obs.citations for obs in conflicts],
            *[hyp.supporting_evidence_citations for hyp in underexplored],
            *[hyp.supporting_evidence_citations for hyp in future_dirs],
        ]
    )

    insufficient = len(all_citations) == 0
    assessment = (
        str(parsed.get("evidence_assessment") or "").strip()
        or f"Gap analysis grounded in {len(all_citations)} verified citation(s) across {len(papers)} paper(s)."
    )

    analysis_id = uuid.uuid4()
    created_at = datetime.now(timezone.utc)
    response = GapDiscoveryResponse(
        analysis_id=analysis_id,
        workspace_id=workspace.id,
        paper_ids_analyzed=[p.id for p in papers],
        collection_scope_notice=scope_notice,
        extracted_evidence=ExtractedEvidenceSection(
            repeatedly_studied_areas=repeated,
            methodological_limitations=limitations,
            conflicting_findings=conflicts,
        ),
        ai_hypotheses=AIHypothesesSection(
            underexplored_topics=underexplored,
            potential_future_directions=future_dirs,
        ),
        citations=all_citations,
        insufficient_evidence=insufficient,
        evidence_assessment=assessment,
        created_at=created_at,
    )

    db.add(
        ResearchAnalysis(
            id=analysis_id,
            workspace_id=workspace.id,
            created_by_id=user.id,
            analysis_type="gap_discovery",
            paper_ids=[str(p.id) for p in papers],
            result=response.model_dump(mode="json"),
        )
    )
    db.commit()
    return response


def _insight_model_to_response(insight: PaperInsight, paper: Paper) -> PaperInsightResponse:
    return PaperInsightResponse(
        id=insight.id,
        paper_id=insight.paper_id,
        workspace_id=insight.workspace_id,
        paper_title=paper.title,
        authors=paper.authors,
        research_problem=CitedSection.model_validate(insight.research_problem),
        objectives=CitedSection.model_validate(insight.objectives),
        methodology=CitedSection.model_validate(insight.methodology),
        key_findings=CitedSection.model_validate(insight.key_findings),
        limitations=CitedSection.model_validate(insight.limitations),
        future_work=CitedSection.model_validate(insight.future_work),
        citations=[CitationSchema.model_validate(c) for c in insight.citations],
        insufficient_evidence=insight.insufficient_evidence,
        model_name=insight.model_name,
        created_at=insight.created_at,
        updated_at=insight.updated_at,
    )


def get_paper_insights(
    db: Session,
    *,
    workspace: Workspace,
    paper_id: uuid.UUID,
) -> PaperInsightResponse:
    """Retrieve stored structured insights for a workspace paper."""
    paper = db.scalar(
        select(Paper).where(Paper.id == paper_id, Paper.workspace_id == workspace.id)
    )
    if paper is None:
        raise NotFoundError("Paper not found in this workspace.")

    insight = db.scalar(select(PaperInsight).where(PaperInsight.paper_id == paper.id))
    if insight is None:
        raise NotFoundError("Insights have not been generated for this paper yet.")

    return _insight_model_to_response(insight, paper)


def generate_paper_insights(
    db: Session,
    *,
    workspace: Workspace,
    user: User,
    paper_id: uuid.UUID,
    force_refresh: bool = False,
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: VectorStore | None = None,
    llm_provider: LLMProvider | None = None,
    settings: Settings | None = None,
) -> PaperInsightResponse:
    """Generate and persist structured insights for a single completed paper."""
    resolved_settings = settings or get_settings()
    papers = _load_completed_papers(
        db, workspace_id=workspace.id, paper_ids=[paper_id]
    )
    paper = papers[0]

    existing = db.scalar(select(PaperInsight).where(PaperInsight.paper_id == paper.id))
    if existing is not None and not force_refresh:
        return _insight_model_to_response(existing, paper)

    resolved_embeddings = embedding_provider or get_embedding_provider(resolved_settings)
    resolved_vector_store = vector_store or get_vector_store(resolved_settings)

    assembled = retrieve_balanced_paper_context(
        db,
        workspace_id=workspace.id,
        paper_ids=[paper.id],
        query_text="research problem objectives methodology key findings limitations future work",
        embedding_provider=resolved_embeddings,
        vector_store=resolved_vector_store,
        per_paper_limit=8,
        max_context_tokens=resolved_settings.RAG_MAX_CONTEXT_TOKENS,
    )

    if not assembled.sources:
        missing_sec = CitedSection(
            summary="Insufficient indexed text retrieved to summarize this section.",
            citations=[],
            insufficient_evidence=True,
        ).model_dump(mode="json")
        if existing is None:
            existing = PaperInsight(
                paper_id=paper.id,
                workspace_id=workspace.id,
                created_by_id=user.id,
                research_problem=missing_sec,
                objectives=missing_sec,
                methodology=missing_sec,
                key_findings=missing_sec,
                limitations=missing_sec,
                future_work=missing_sec,
                citations=[],
                insufficient_evidence=True,
                model_name=None,
            )
            db.add(existing)
        else:
            existing.research_problem = missing_sec
            existing.objectives = missing_sec
            existing.methodology = missing_sec
            existing.key_findings = missing_sec
            existing.limitations = missing_sec
            existing.future_work = missing_sec
            existing.citations = []
            existing.insufficient_evidence = True
        db.commit()
        db.refresh(existing)
        return _insight_model_to_response(existing, paper)

    user_prompt = (
        f"Paper Title: {paper.title} (paper_id={paper.id})\n\n"
        f"Retrieved Excerpts:\n{assembled.context_text}"
    )

    resolved_llm = llm_provider or get_llm_provider(resolved_settings)
    llm_res = resolved_llm.generate(
        [
            LLMMessage(role="system", content=_INSIGHTS_SYSTEM_PROMPT),
            LLMMessage(role="user", content=user_prompt),
        ],
        temperature=0.1,
        max_tokens=1600,
        json_mode=True,
    )

    parsed = parse_llm_json(llm_res.content)
    raw_quotes = (
        parsed.get("supporting_quotes")
        if isinstance(parsed.get("supporting_quotes"), dict)
        else {}
    )

    sections = {
        key: _verify_cited_section(
            parsed.get(key),
            assembled.source_map,
            raw_quotes,
            allowed_paper_id=paper.id,
        )
        for key in (
            "research_problem",
            "objectives",
            "methodology",
            "key_findings",
            "limitations",
            "future_work",
        )
    }

    all_citations = _collect_unique_citations(
        [sec.citations for sec in sections.values()]
    )
    insufficient = len(all_citations) == 0

    serialized_citations = json.loads(
        json.dumps([c.model_dump(mode="json") for c in all_citations])
    )
    section_payloads = {
        key: sec.model_dump(mode="json") for key, sec in sections.items()
    }

    if existing is None:
        existing = PaperInsight(
            paper_id=paper.id,
            workspace_id=workspace.id,
            created_by_id=user.id,
            research_problem=section_payloads["research_problem"],
            objectives=section_payloads["objectives"],
            methodology=section_payloads["methodology"],
            key_findings=section_payloads["key_findings"],
            limitations=section_payloads["limitations"],
            future_work=section_payloads["future_work"],
            citations=serialized_citations,
            insufficient_evidence=insufficient,
            model_name=llm_res.model,
        )
        db.add(existing)
    else:
        existing.research_problem = section_payloads["research_problem"]
        existing.objectives = section_payloads["objectives"]
        existing.methodology = section_payloads["methodology"]
        existing.key_findings = section_payloads["key_findings"]
        existing.limitations = section_payloads["limitations"]
        existing.future_work = section_payloads["future_work"]
        existing.citations = serialized_citations
        existing.insufficient_evidence = insufficient
        existing.model_name = llm_res.model
        existing.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(existing)
    return _insight_model_to_response(existing, paper)
