from datetime import datetime, timezone
import logging
import uuid

from sqlalchemy import delete, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.ingestion.chunker import chunk_extracted_pages
from app.ingestion.pdf_extractor import extract_pdf_content
from app.models.paper import DocumentChunk, Paper, PaperStatus
from app.retrieval.embeddings import EmbeddingProvider, get_embedding_provider
from app.retrieval.vector_store import (
    ChunkVectorRecord,
    VectorStore,
    get_vector_store,
)
from app.services.storage import StorageBackend, get_storage_backend

logger = logging.getLogger(__name__)


def _mark_failed(db: Session, paper_id: uuid.UUID, message: str) -> None:
    db.rollback()
    paper = db.get(Paper, paper_id)
    if paper is None:
        return
    paper.status = PaperStatus.FAILED.value
    paper.error_message = message[:1000]
    paper.updated_at = datetime.now(timezone.utc)
    db.commit()


def run_paper_ingestion(
    paper_id: uuid.UUID,
    *,
    session_factory: sessionmaker[Session] | None = None,
    storage: StorageBackend | None = None,
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> None:
    """Execute end-to-end PDF extraction, chunking, embedding, and Qdrant indexing."""
    resolved_settings = settings or get_settings()
    factory = session_factory or get_session_factory()
    if factory is None:
        logger.error("Cannot ingest paper %s: database session factory unavailable.", paper_id)
        return

    with factory() as db:
        claim_result = db.execute(
            update(Paper)
            .where(Paper.id == paper_id, Paper.status == PaperStatus.UPLOADED.value)
            .values(
                status=PaperStatus.PROCESSING.value,
                error_message=None,
                updated_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

        if claim_result.rowcount == 0:
            logger.info(
                "Skipping ingestion for paper %s (not in uploaded state).",
                paper_id,
            )
            return

        paper = db.get(Paper, paper_id)
        if paper is None:
            return

        resolved_vector_store: VectorStore | None = None
        vectors_written = False

        try:
            resolved_storage = storage or get_storage_backend(resolved_settings)
            if not paper.storage_key:
                raise ValueError("Missing storage key for uploaded PDF.")

            pdf_bytes = resolved_storage.read(paper.storage_key)
            extracted = extract_pdf_content(pdf_bytes)

            chunks = chunk_extracted_pages(
                paper.id,
                extracted.pages,
                chunk_size=resolved_settings.CHUNK_SIZE_CHARS,
                chunk_overlap=resolved_settings.CHUNK_OVERLAP_CHARS,
            )
            if not chunks:
                raise ValueError("PDF produced zero text chunks after extraction.")

            resolved_embeddings = embedding_provider or get_embedding_provider(
                resolved_settings
            )
            resolved_vector_store = vector_store or get_vector_store(resolved_settings)

            embeddings = resolved_embeddings.embed_texts(
                [chunk.content for chunk in chunks]
            )
            if len(embeddings) != len(chunks):
                raise RuntimeError(
                    "Embedding count mismatch relative to generated chunks."
                )

            vector_records = [
                ChunkVectorRecord(
                    chunk_id=chunk.chunk_id,
                    paper_id=paper.id,
                    workspace_id=paper.workspace_id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    embedding=embedding,
                )
                for chunk, embedding in zip(chunks, embeddings, strict=True)
            ]

            resolved_vector_store.ensure_collection(len(embeddings[0]))
            resolved_vector_store.delete_by_paper_id(paper.id)
            resolved_vector_store.upsert_chunks(vector_records)
            vectors_written = True

            # Persist PostgreSQL chunks and mark completed atomically
            db.execute(
                delete(DocumentChunk).where(DocumentChunk.paper_id == paper.id)
            )
            for chunk in chunks:
                db.add(
                    DocumentChunk(
                        id=chunk.chunk_id,
                        paper_id=paper.id,
                        workspace_id=paper.workspace_id,
                        page_number=chunk.page_number,
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        token_count=chunk.token_count,
                        qdrant_point_id=str(chunk.chunk_id),
                    )
                )

            paper.page_count = extracted.page_count
            paper.chunk_count = len(chunks)
            if paper.authors is None and extracted.authors is not None:
                paper.authors = extracted.authors
            paper.status = PaperStatus.COMPLETED.value
            paper.processed_at = datetime.now(timezone.utc)
            paper.error_message = None
            paper.updated_at = datetime.now(timezone.utc)
            db.commit()

            logger.info(
                "Completed ingestion for paper %s (%d pages, %d chunks).",
                paper.id,
                extracted.page_count,
                len(chunks),
            )
        except Exception as exc:
            logger.exception("Ingestion failed for paper %s", paper_id)
            if vectors_written and resolved_vector_store is not None:
                try:
                    resolved_vector_store.delete_by_paper_id(paper_id)
                except Exception:
                    logger.warning(
                        "Failed to roll back Qdrant vectors for failed paper %s",
                        paper_id,
                    )
            _mark_failed(db, paper_id, str(exc) or type(exc).__name__)
