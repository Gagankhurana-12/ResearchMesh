from datetime import datetime, timezone
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, NotFoundError
from app.llm.base import LLMMessage, LLMProvider
from app.llm.groq_provider import get_llm_provider
from app.models.conversation import Conversation, Message
from app.models.paper import Paper, PaperStatus
from app.models.user import User
from app.models.workspace import Workspace
from app.research.citation_verifier import (
    VerifiedRAGResult,
    verify_llm_response,
)
from app.retrieval.context_builder import hydrate_and_assemble_context
from app.retrieval.embeddings import EmbeddingProvider, get_embedding_provider
from app.retrieval.vector_store import VectorStore, get_vector_store
from app.schemas.chat import (
    ChatAskRequest,
    ChatAskResponse,
    CitationSchema,
    ConversationDetailResponse,
    MessageResponse,
    PaperUsedSchema,
)

_SYSTEM_PROMPT = """You are ResearchMesh, an academic research intelligence assistant.
Answer the user's question strictly using the provided source excerpts ([S1], [S2], ...).

Rules you MUST follow:
1. Only state findings, methods, numbers, or claims directly supported by the provided sources.
2. Cite sources inline using ONLY the exact tags provided (e.g., [S1], [S2]) and list every cited tag in "cited_source_ids".
3. Never invent paper titles, authors, page numbers, or citation identifiers.
4. If the provided sources do not contain enough evidence to answer the question reliably, set "insufficient_evidence" to true, explain clearly what is missing in "answer", and set "confidence" to "low".
5. When synthesizing across multiple papers, explicitly note how each cited source contributes or differs.

Return ONLY a valid JSON object with these keys:
{
  "answer": "string",
  "cited_source_ids": ["S1"],
  "supporting_quotes": {"S1": "exact short quote copied verbatim from S1"},
  "insufficient_evidence": false,
  "confidence": "high" | "medium" | "low",
  "evidence_assessment": "brief summary of evidence strength and coverage"
}"""


def _derive_conversation_title(question: str) -> str:
    cleaned = " ".join(question.split())
    if len(cleaned) <= 80:
        return cleaned
    return f"{cleaned[:77].rstrip()}..."


def _persist_turn(
    db: Session,
    *,
    conversation: Conversation,
    question: str,
    result: VerifiedRAGResult,
) -> ChatAskResponse:
    user_msg = Message(
        conversation_id=conversation.id,
        role="user",
        content=question,
    )
    serialized_citations = [
        {
            "source_tag": c.source_tag,
            "chunk_id": str(c.chunk_id),
            "paper_id": str(c.paper_id),
            "paper_title": c.paper_title,
            "page_number": c.page_number,
            "supporting_excerpt": c.supporting_excerpt,
            "similarity_score": c.similarity_score,
        }
        for c in result.citations
    ]
    serialized_papers = [
        {
            "paper_id": str(p.paper_id),
            "title": p.title,
            "authors": p.authors,
            "pages_cited": p.pages_cited,
        }
        for p in result.papers_used
    ]
    assistant_msg = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=result.answer,
        citations=serialized_citations,
        evidence_metadata={
            "papers_used": serialized_papers,
            "confidence": result.confidence,
            "evidence_assessment": result.evidence_assessment,
            "insufficient_evidence": result.insufficient_evidence,
        },
    )

    db.add(user_msg)
    db.add(assistant_msg)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_msg)

    return ChatAskResponse(
        conversation_id=conversation.id,
        message_id=assistant_msg.id,
        answer=result.answer,
        citations=[CitationSchema.model_validate(c) for c in serialized_citations],
        papers_used=[PaperUsedSchema.model_validate(p) for p in serialized_papers],
        confidence=result.confidence,
        evidence_assessment=result.evidence_assessment,
        insufficient_evidence=result.insufficient_evidence,
        created_at=assistant_msg.created_at,
    )


def _get_or_create_conversation(
    db: Session,
    *,
    workspace: Workspace,
    user: User,
    conversation_id: uuid.UUID | None,
    question: str,
) -> tuple[Conversation, list[Message]]:
    if conversation_id is None:
        conversation = Conversation(
            workspace_id=workspace.id,
            user_id=user.id,
            title=_derive_conversation_title(question),
        )
        db.add(conversation)
        db.flush()
        return conversation, []

    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.workspace_id != workspace.id:
        raise NotFoundError("Conversation not found in this workspace.")
    if conversation.user_id != user.id:
        raise ForbiddenError("You do not have access to this conversation.")

    history = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc())
        ).all()
    )
    return conversation, history


def _validate_target_papers(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    paper_ids: list[uuid.UUID] | None,
) -> int:
    """Validate selected papers belong to workspace and return count of completed papers."""
    if paper_ids:
        found_papers = list(
            db.scalars(
                select(Paper).where(
                    Paper.workspace_id == workspace_id,
                    Paper.id.in_(paper_ids),
                )
            ).all()
        )
        if len(found_papers) != len(paper_ids):
            raise NotFoundError(
                "One or more selected paper IDs were not found in this workspace."
            )
        return sum(
            1 for p in found_papers if p.status == PaperStatus.COMPLETED.value
        )

    completed_count = db.scalar(
        select(func.count(Paper.id)).where(
            Paper.workspace_id == workspace_id,
            Paper.status == PaperStatus.COMPLETED.value,
        )
    )
    return int(completed_count or 0)


def ask_research_question(
    db: Session,
    *,
    workspace: Workspace,
    user: User,
    payload: ChatAskRequest,
    embedding_provider: EmbeddingProvider | None = None,
    vector_store: VectorStore | None = None,
    llm_provider: LLMProvider | None = None,
    settings: Settings | None = None,
) -> ChatAskResponse:
    """Run grounded RAG retrieval, LLM synthesis, citation verification, and persistence."""
    resolved_settings = settings or get_settings()

    completed_count = _validate_target_papers(
        db,
        workspace_id=workspace.id,
        paper_ids=payload.paper_ids,
    )
    conversation, history = _get_or_create_conversation(
        db,
        workspace=workspace,
        user=user,
        conversation_id=payload.conversation_id,
        question=payload.question,
    )

    if completed_count == 0:
        empty_result = VerifiedRAGResult(
            answer=(
                "There is insufficient evidence to answer because no completed, "
                "indexed papers are available in the selected scope."
            ),
            citations=[],
            papers_used=[],
            confidence="low",
            evidence_assessment="No completed papers found in PostgreSQL for this query.",
            insufficient_evidence=True,
            rejected_citation_ids=[],
        )
        return _persist_turn(
            db, conversation=conversation, question=payload.question, result=empty_result
        )

    resolved_embeddings = embedding_provider or get_embedding_provider(resolved_settings)
    resolved_vector_store = vector_store or get_vector_store(resolved_settings)

    query_embedding = resolved_embeddings.embed_query(payload.question)
    top_k = payload.top_k or resolved_settings.RAG_TOP_K

    vector_hits = resolved_vector_store.search_chunks(
        query_embedding=query_embedding,
        workspace_id=workspace.id,
        paper_ids=payload.paper_ids,
        limit=top_k,
        score_threshold=resolved_settings.RAG_MIN_SIMILARITY_SCORE,
    )

    assembled = hydrate_and_assemble_context(
        db,
        workspace_id=workspace.id,
        vector_hits=vector_hits,
        history=history,
        max_context_tokens=resolved_settings.RAG_MAX_CONTEXT_TOKENS,
        max_history_turns=resolved_settings.RAG_MAX_HISTORY_TURNS,
        max_history_tokens=resolved_settings.RAG_MAX_HISTORY_TOKENS,
    )

    if not assembled.sources:
        no_hits_result = VerifiedRAGResult(
            answer=(
                "There is insufficient evidence in the selected workspace papers to "
                "answer this question reliably."
            ),
            citations=[],
            papers_used=[],
            confidence="low",
            evidence_assessment="No retrieved passages met the similarity and verification checks.",
            insufficient_evidence=True,
            rejected_citation_ids=[],
        )
        return _persist_turn(
            db, conversation=conversation, question=payload.question, result=no_hits_result
        )

    resolved_llm = llm_provider or get_llm_provider(resolved_settings)
    user_prompt = (
        f"Retrieved Sources:\n{assembled.context_text}\n\n"
        f"Research Question:\n{payload.question}"
    )

    llm_messages = [
        LLMMessage(role="system", content=_SYSTEM_PROMPT),
        *assembled.history_messages,
        LLMMessage(role="user", content=user_prompt),
    ]

    llm_response = resolved_llm.generate(
        llm_messages,
        temperature=0.1,
        max_tokens=1400,
        json_mode=True,
    )

    verified = verify_llm_response(llm_response.content, assembled.source_map)
    return _persist_turn(
        db, conversation=conversation, question=payload.question, result=verified
    )


def list_workspace_conversations(
    db: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> list[Conversation]:
    """List conversations belonging to the current user inside a workspace."""
    stmt = (
        select(Conversation)
        .where(
            Conversation.workspace_id == workspace_id,
            Conversation.user_id == user_id,
        )
        .order_by(Conversation.updated_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_conversation_detail(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> ConversationDetailResponse:
    """Fetch a conversation and its stored messages with ownership checks."""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.workspace_id != workspace_id:
        raise NotFoundError("Conversation not found in this workspace.")
    if conversation.user_id != user_id:
        raise ForbiddenError("You do not have access to this conversation.")

    messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc())
        ).all()
    )

    formatted_messages: list[MessageResponse] = []
    for msg in messages:
        meta = msg.evidence_metadata or {}
        formatted_messages.append(
            MessageResponse(
                id=msg.id,
                conversation_id=msg.conversation_id,
                role=msg.role,  # type: ignore[arg-type]
                content=msg.content,
                citations=(
                    [CitationSchema.model_validate(c) for c in msg.citations]
                    if msg.citations is not None
                    else None
                ),
                papers_used=(
                    [
                        PaperUsedSchema.model_validate(p)
                        for p in meta.get("papers_used", [])
                    ]
                    if "papers_used" in meta
                    else None
                ),
                confidence=meta.get("confidence"),
                evidence_assessment=meta.get("evidence_assessment"),
                insufficient_evidence=meta.get("insufficient_evidence"),
                created_at=msg.created_at,
            )
        )

    return ConversationDetailResponse(
        id=conversation.id,
        workspace_id=conversation.workspace_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=formatted_messages,
    )


def delete_conversation(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
) -> None:
    """Delete a conversation owned by the current user."""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.workspace_id != workspace_id:
        raise NotFoundError("Conversation not found in this workspace.")
    if conversation.user_id != user_id:
        raise ForbiddenError("You do not have access to this conversation.")

    db.delete(conversation)
    db.commit()
