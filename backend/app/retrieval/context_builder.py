from dataclasses import dataclass
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.base import LLMMessage
from app.models.conversation import Message
from app.models.paper import DocumentChunk, Paper, PaperStatus
from app.retrieval.vector_store import RetrievedVectorChunk


@dataclass(slots=True)
class RetrievedSource:
    """Authoritative PostgreSQL-backed source chunk paired with retrieval score."""

    source_tag: str
    chunk_id: uuid.UUID
    paper_id: uuid.UUID
    paper_title: str
    authors: list[str] | None
    publication_year: int | None
    page_number: int
    chunk_index: int
    content: str
    token_count: int
    score: float


@dataclass(slots=True)
class AssembledContext:
    """Prompt context and lookup map constrained within token budgets."""

    sources: list[RetrievedSource]
    source_map: dict[str, RetrievedSource]
    context_text: str
    history_messages: list[LLMMessage]
    total_context_tokens: int


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def trim_conversation_history(
    messages: list[Message],
    *,
    max_turns: int,
    max_tokens: int,
) -> list[LLMMessage]:
    """Select the most recent conversation messages fitting within turn and token limits."""
    if max_turns <= 0 or max_tokens <= 0 or not messages:
        return []

    recent = messages[-max_turns:]
    selected_reversed: list[LLMMessage] = []
    running_tokens = 0

    for msg in reversed(recent):
        if msg.role not in ("user", "assistant"):
            continue
        msg_tokens = _estimate_tokens(msg.content)
        if selected_reversed and running_tokens + msg_tokens > max_tokens:
            break
        if msg_tokens > max_tokens and not selected_reversed:
            truncated = msg.content[: max_tokens * 4]
            selected_reversed.append(LLMMessage(role=msg.role, content=truncated))
            break
        selected_reversed.append(LLMMessage(role=msg.role, content=msg.content))
        running_tokens += msg_tokens

    selected_reversed.reverse()
    return selected_reversed


def hydrate_and_assemble_context(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    vector_hits: list[RetrievedVectorChunk],
    history: list[Message],
    max_context_tokens: int = 3500,
    max_history_turns: int = 6,
    max_history_tokens: int = 1000,
) -> AssembledContext:
    """Verify Qdrant hits against PostgreSQL metadata and pack context within token budget."""
    history_messages = trim_conversation_history(
        history,
        max_turns=max_history_turns,
        max_tokens=max_history_tokens,
    )

    if not vector_hits:
        return AssembledContext(
            sources=[],
            source_map={},
            context_text="",
            history_messages=history_messages,
            total_context_tokens=0,
        )

    best_score_by_chunk: dict[uuid.UUID, float] = {}
    for hit in vector_hits:
        prev = best_score_by_chunk.get(hit.chunk_id)
        if prev is None or hit.score > prev:
            best_score_by_chunk[hit.chunk_id] = hit.score

    stmt = (
        select(DocumentChunk, Paper)
        .join(Paper, DocumentChunk.paper_id == Paper.id)
        .where(
            DocumentChunk.id.in_(list(best_score_by_chunk.keys())),
            Paper.workspace_id == workspace_id,
            Paper.status == PaperStatus.COMPLETED.value,
        )
    )
    rows = db.execute(stmt).all()

    ranked_rows = sorted(
        rows,
        key=lambda row: best_score_by_chunk.get(row[0].id, 0.0),
        reverse=True,
    )

    sources: list[RetrievedSource] = []
    source_map: dict[str, RetrievedSource] = {}
    context_blocks: list[str] = []
    total_tokens = 0

    for idx, (chunk, paper) in enumerate(ranked_rows, start=1):
        source_tag = f"S{idx}"
        chunk_tokens = (chunk.token_count or _estimate_tokens(chunk.content)) + 30
        if sources and total_tokens + chunk_tokens > max_context_tokens:
            continue

        source = RetrievedSource(
            source_tag=source_tag,
            chunk_id=chunk.id,
            paper_id=paper.id,
            paper_title=paper.title,
            authors=paper.authors,
            publication_year=paper.publication_year,
            page_number=chunk.page_number,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            token_count=chunk.token_count or _estimate_tokens(chunk.content),
            score=best_score_by_chunk[chunk.id],
        )
        sources.append(source)
        source_map[source_tag] = source
        context_blocks.append(
            f"[{source_tag}] Paper Title: {paper.title} | "
            f"Paper ID: {paper.id} | Page: {chunk.page_number}\n"
            f"Excerpt:\n{chunk.content}"
        )
        total_tokens += chunk_tokens

    return AssembledContext(
        sources=sources,
        source_map=source_map,
        context_text="\n\n---\n\n".join(context_blocks),
        history_messages=history_messages,
        total_context_tokens=total_tokens,
    )
