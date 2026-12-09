from dataclasses import dataclass
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_workspace_access
from app.db.session import get_db
from app.ingestion.pipeline import run_paper_ingestion
from app.models.paper import Paper
from app.models.user import User
from app.models.workspace import Workspace
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.vector_store import VectorStore
from app.schemas.paper import (
    PaperDetailResponse,
    PaperResponse,
    PaperStatusResponse,
)
from app.services.paper_service import (
    create_paper_upload,
    delete_workspace_paper,
    get_workspace_paper,
    list_workspace_papers,
    prepare_paper_retry,
)
from app.services.storage import StorageBackend

router = APIRouter(
    prefix="/workspaces/{workspace_id}/papers",
    tags=["Papers"],
)


@dataclass(slots=True)
class IngestionRuntime:
    """Optional runtime dependencies (overridable in tests)."""

    storage: StorageBackend | None = None
    embedding_provider: EmbeddingProvider | None = None
    vector_store: VectorStore | None = None


def get_ingestion_runtime() -> IngestionRuntime:
    """Default runtime configuration resolving backends from Settings."""
    return IngestionRuntime()


@router.post(
    "",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a PDF research paper and schedule asynchronous ingestion",
)
async def upload_paper_route(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    runtime: IngestionRuntime = Depends(get_ingestion_runtime),
) -> Paper:
    """Validate and store a PDF, then queue background extraction and indexing."""
    file_bytes = await file.read()
    paper = create_paper_upload(
        db,
        workspace=workspace,
        uploaded_by=current_user,
        filename=file.filename,
        file_bytes=file_bytes,
        title_override=title,
        storage=runtime.storage,
    )

    background_tasks.add_task(
        run_paper_ingestion,
        paper.id,
        storage=runtime.storage,
        embedding_provider=runtime.embedding_provider,
        vector_store=runtime.vector_store,
    )
    return paper


@router.get(
    "",
    response_model=list[PaperResponse],
    summary="List all papers in a workspace",
)
def list_papers_route(
    workspace: Workspace = Depends(require_workspace_access),
    db: Session = Depends(get_db),
) -> list[Paper]:
    """List workspace papers ordered by upload time descending."""
    return list_workspace_papers(db, workspace.id)


@router.get(
    "/{paper_id}",
    response_model=PaperDetailResponse,
    summary="Get paper metadata and extracted chunks",
)
def get_paper_route(
    paper_id: uuid.UUID,
    workspace: Workspace = Depends(require_workspace_access),
    db: Session = Depends(get_db),
) -> Paper:
    """Fetch a single paper and its page-indexed chunks."""
    return get_workspace_paper(db, workspace.id, paper_id)


@router.get(
    "/{paper_id}/status",
    response_model=PaperStatusResponse,
    summary="Check paper ingestion status",
)
def get_paper_status_route(
    paper_id: uuid.UUID,
    workspace: Workspace = Depends(require_workspace_access),
    db: Session = Depends(get_db),
) -> Paper:
    """Return current processing state, chunk count, and any failure reason."""
    return get_workspace_paper(db, workspace.id, paper_id)


@router.post(
    "/{paper_id}/retry",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry ingestion for a failed paper",
)
def retry_paper_route(
    paper_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    workspace: Workspace = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    runtime: IngestionRuntime = Depends(get_ingestion_runtime),
) -> Paper:
    """Reset a failed paper to 'uploaded' and schedule background re-ingestion."""
    paper = prepare_paper_retry(db, workspace.id, paper_id)
    background_tasks.add_task(
        run_paper_ingestion,
        paper.id,
        storage=runtime.storage,
        embedding_provider=runtime.embedding_provider,
        vector_store=runtime.vector_store,
    )
    return paper


@router.delete(
    "/{paper_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a paper, its stored PDF, DB chunks, and Qdrant vectors",
)
def delete_paper_route(
    paper_id: uuid.UUID,
    workspace: Workspace = Depends(require_workspace_access),
    db: Session = Depends(get_db),
    runtime: IngestionRuntime = Depends(get_ingestion_runtime),
) -> Response:
    """Delete a paper and clean up all associated metadata and vectors."""
    delete_workspace_paper(
        db,
        workspace.id,
        paper_id,
        storage=runtime.storage,
        vector_store=runtime.vector_store,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
