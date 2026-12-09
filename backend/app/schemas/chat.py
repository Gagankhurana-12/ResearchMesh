from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatAskRequest(BaseModel):
    """Request payload for asking a grounded research question."""

    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    paper_ids: list[uuid.UUID] | None = None
    top_k: int | None = Field(default=None, ge=1, le=25)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be blank.")
        return cleaned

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


class CitationSchema(BaseModel):
    """Verified citation backed by an actual retrieved chunk."""

    source_tag: str
    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    paper_title: str
    page_number: int
    supporting_excerpt: str
    similarity_score: float


class PaperUsedSchema(BaseModel):
    """Summary of a paper referenced by verified citations."""

    paper_id: uuid.UUID
    title: str
    authors: list[str] | None = None
    pages_cited: list[int]


class ChatAskResponse(BaseModel):
    """Structured citation-verified RAG response."""

    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    citations: list[CitationSchema]
    papers_used: list[PaperUsedSchema]
    confidence: Literal["high", "medium", "low"]
    evidence_assessment: str
    insufficient_evidence: bool
    created_at: datetime


class MessageResponse(BaseModel):
    """Stored conversation message with optional citation metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    citations: list[CitationSchema] | None = None
    papers_used: list[PaperUsedSchema] | None = None
    confidence: Literal["high", "medium", "low"] | None = None
    evidence_assessment: str | None = None
    insufficient_evidence: bool | None = None
    created_at: datetime


class ConversationSummaryResponse(BaseModel):
    """Conversation metadata returned in workspace listing."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationSummaryResponse):
    """Conversation including ordered message history."""

    messages: list[MessageResponse]
