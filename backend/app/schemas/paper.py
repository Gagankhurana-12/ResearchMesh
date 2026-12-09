from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict

PaperStatusType = Literal["uploaded", "processing", "completed", "failed"]


class DocumentChunkResponse(BaseModel):
    """Chunk record preserving paper_id, page_number, and stable chunk_id."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    paper_id: uuid.UUID
    page_number: int
    chunk_index: int
    content: str
    token_count: int | None
    qdrant_point_id: str | None
    created_at: datetime


class PaperResponse(BaseModel):
    """Paper metadata and ingestion state."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    uploaded_by_id: uuid.UUID | None
    title: str
    authors: list[str] | None
    publication_year: int | None
    abstract: str | None
    filename: str
    storage_backend: str
    file_size_bytes: int | None
    page_count: int | None
    chunk_count: int
    status: PaperStatusType
    error_message: str | None
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PaperDetailResponse(PaperResponse):
    """Detailed paper view including extracted chunks with page provenance."""

    chunks: list[DocumentChunkResponse] = []


class PaperStatusResponse(BaseModel):
    """Lightweight processing status response for polling."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    status: PaperStatusType
    page_count: int | None
    chunk_count: int
    error_message: str | None
    processed_at: datetime | None
    updated_at: datetime
