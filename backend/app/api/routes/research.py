import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_workspace_access
from app.api.routes.chat import RAGRuntime, get_rag_runtime
from app.db.session import get_db
from app.models.user import User
from app.models.workspace import Workspace
from app.research.intelligence_service import (
    compare_papers,
    discover_research_gaps,
    generate_paper_insights,
    get_paper_insights,
)
from app.schemas.research import (
    GapDiscoveryRequest,
    GapDiscoveryResponse,
    PaperCompareRequest,
    PaperComparisonResponse,
    PaperInsightGenerateRequest,
    PaperInsightResponse,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Research Intelligence"],
)


@router.post(
    "/research/compare",
    response_model=PaperComparisonResponse,
    summary="Compare two or more uploaded papers with page-level citations",
)
def compare_papers_route(
    payload: PaperCompareRequest,
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    runtime: RAGRuntime = Depends(get_rag_runtime),
) -> PaperComparisonResponse:
    """Compare selected completed papers across objectives, methods, datasets, findings, and limitations."""
    return compare_papers(
        db,
        workspace=workspace,
        user=current_user,
        payload=payload,
        embedding_provider=runtime.embedding_provider,
        vector_store=runtime.vector_store,
        llm_provider=runtime.llm_provider,
    )


@router.post(
    "/research/gaps",
    response_model=GapDiscoveryResponse,
    summary="Discover evidence-backed patterns and AI-generated gap hypotheses",
)
def discover_gaps_route(
    payload: GapDiscoveryRequest,
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    runtime: RAGRuntime = Depends(get_rag_runtime),
) -> GapDiscoveryResponse:
    """Analyze the workspace paper collection, clearly separating extracted evidence from AI hypotheses."""
    return discover_research_gaps(
        db,
        workspace=workspace,
        user=current_user,
        payload=payload,
        embedding_provider=runtime.embedding_provider,
        vector_store=runtime.vector_store,
        llm_provider=runtime.llm_provider,
    )


@router.post(
    "/papers/{paper_id}/insights",
    response_model=PaperInsightResponse,
    summary="Generate and store structured insights for a completed paper",
)
def generate_insights_route(
    paper_id: uuid.UUID,
    payload: PaperInsightGenerateRequest = PaperInsightGenerateRequest(),
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    runtime: RAGRuntime = Depends(get_rag_runtime),
) -> PaperInsightResponse:
    """Generate (or return cached) structured summary insights for a single paper."""
    return generate_paper_insights(
        db,
        workspace=workspace,
        user=current_user,
        paper_id=paper_id,
        force_refresh=payload.force_refresh,
        embedding_provider=runtime.embedding_provider,
        vector_store=runtime.vector_store,
        llm_provider=runtime.llm_provider,
    )


@router.get(
    "/papers/{paper_id}/insights",
    response_model=PaperInsightResponse,
    summary="Get stored structured insights for a paper",
)
def get_insights_route(
    paper_id: uuid.UUID,
    workspace: Workspace = Depends(require_workspace_access),
    db: Session = Depends(get_db),
) -> PaperInsightResponse:
    """Return previously generated and stored paper insights."""
    return get_paper_insights(db, workspace=workspace, paper_id=paper_id)
