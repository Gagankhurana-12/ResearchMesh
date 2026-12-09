import hashlib
from pathlib import Path
import uuid

import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.ingestion.pdf_extractor import (
    _clean_metadata_value,
    _parse_authors,
    validate_pdf_bytes,
)
from app.models.paper import Paper, PaperStatus
from app.models.user import User
from app.models.workspace import Workspace
from app.retrieval.vector_store import VectorStore, get_vector_store
from app.services.storage import (
    StorageBackend,
    get_storage_backend,
    sanitize_filename,
)


def _extract_initial_metadata(
    data: bytes,
) -> tuple[int, str | None, list[str] | None]:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        metadata = doc.metadata or {}
        title = _clean_metadata_value(metadata.get("title"))
        authors = _parse_authors(metadata.get("author"))
        return doc.page_count, title, authors


def create_paper_upload(
    db: Session,
    *,
    workspace: Workspace,
    uploaded_by: User,
    filename: str | None,
    file_bytes: bytes,
    title_override: str | None = None,
    storage: StorageBackend | None = None,
    settings: Settings | None = None,
) -> Paper:
    """Validate an uploaded PDF, store it, and create an 'uploaded' Paper record."""
    resolved_settings = settings or get_settings()
    max_bytes = resolved_settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    validate_pdf_bytes(file_bytes, filename, max_bytes=max_bytes)

    file_sha256 = hashlib.sha256(file_bytes).hexdigest()
    duplicate = db.scalar(
        select(Paper).where(
            Paper.workspace_id == workspace.id,
            Paper.file_sha256 == file_sha256,
            Paper.status != PaperStatus.FAILED.value,
        )
    )
    if duplicate is not None:
        raise ConflictError(
            "This PDF has already been uploaded to this workspace.",
            details={"existing_paper_id": str(duplicate.id)},
        )

    page_count, extracted_title, extracted_authors = _extract_initial_metadata(
        file_bytes
    )

    safe_filename = sanitize_filename(filename or "document.pdf")
    cleaned_override = (
        title_override.strip() if title_override and title_override.strip() else None
    )
    resolved_title = (
        cleaned_override or extracted_title or Path(safe_filename).stem
    )[:500]

    paper_id = uuid.uuid4()
    resolved_storage = storage or get_storage_backend(resolved_settings)
    storage_key = f"workspaces/{workspace.id}/papers/{paper_id}/{safe_filename}"
    stored_key = resolved_storage.save(
        storage_key, file_bytes, content_type="application/pdf"
    )

    paper = Paper(
        id=paper_id,
        workspace_id=workspace.id,
        uploaded_by_id=uploaded_by.id,
        title=resolved_title,
        authors=extracted_authors,
        filename=safe_filename,
        file_path=stored_key,
        file_sha256=file_sha256,
        storage_backend=resolved_storage.backend_name,
        storage_key=stored_key,
        file_size_bytes=len(file_bytes),
        page_count=page_count,
        chunk_count=0,
        status=PaperStatus.UPLOADED.value,
    )
    db.add(paper)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            resolved_storage.delete(stored_key)
        except Exception:
            pass
        raise

    db.refresh(paper)
    return paper


def list_workspace_papers(db: Session, workspace_id: uuid.UUID) -> list[Paper]:
    """List all papers belonging to a workspace ordered newest first."""
    stmt = (
        select(Paper)
        .where(Paper.workspace_id == workspace_id)
        .order_by(Paper.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_workspace_paper(
    db: Session, workspace_id: uuid.UUID, paper_id: uuid.UUID
) -> Paper:
    """Fetch a paper scoped to a workspace or raise NotFoundError."""
    paper = db.scalar(
        select(Paper).where(
            Paper.id == paper_id,
            Paper.workspace_id == workspace_id,
        )
    )
    if paper is None:
        raise NotFoundError("Paper not found in this workspace.")
    return paper


def prepare_paper_retry(
    db: Session, workspace_id: uuid.UUID, paper_id: uuid.UUID
) -> Paper:
    """Reset a failed paper back to 'uploaded' so ingestion can be retried safely."""
    paper = get_workspace_paper(db, workspace_id, paper_id)
    if paper.status != PaperStatus.FAILED.value:
        raise ConflictError(
            f"Cannot retry ingestion when paper status is '{paper.status}'."
        )

    paper.status = PaperStatus.UPLOADED.value
    paper.error_message = None
    db.commit()
    db.refresh(paper)
    return paper


def delete_workspace_paper(
    db: Session,
    workspace_id: uuid.UUID,
    paper_id: uuid.UUID,
    *,
    storage: StorageBackend | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> None:
    """Delete Qdrant vectors, stored PDF file, and PostgreSQL paper/chunk records."""
    resolved_settings = settings or get_settings()
    paper = get_workspace_paper(db, workspace_id, paper_id)

    if paper.status == PaperStatus.PROCESSING.value:
        raise ConflictError(
            "Cannot delete a paper while ingestion is currently processing."
        )

    if vector_store is not None:
        vector_store.delete_by_paper_id(paper.id)
    elif resolved_settings.QDRANT_URL or paper.chunk_count > 0:
        get_vector_store(resolved_settings).delete_by_paper_id(paper.id)

    if paper.storage_key:
        resolved_storage = storage or get_storage_backend(resolved_settings)
        resolved_storage.delete(paper.storage_key)

    db.delete(paper)
    db.commit()
