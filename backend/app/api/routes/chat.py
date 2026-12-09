from dataclasses import dataclass
import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_workspace_access
from app.db.session import get_db
from app.llm.base import LLMProvider
from app.models.conversation import Conversation
from app.models.user import User
from app.models.workspace import Workspace
from app.research.rag_service import (
    ask_research_question,
    delete_conversation,
    get_conversation_detail,
    list_workspace_conversations,
)
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.vector_store import VectorStore
from app.schemas.chat import (
    ChatAskRequest,
    ChatAskResponse,
    ConversationDetailResponse,
    ConversationSummaryResponse,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    tags=["Research Chat"],
)


@dataclass(slots=True)
class RAGRuntime:
    """Optional runtime dependencies for RAG execution (overridable in tests)."""

    embedding_provider: EmbeddingProvider | None = None
    vector_store: VectorStore | None = None
    llm_provider: LLMProvider | None = None


def get_rag_runtime() -> RAGRuntime:
    """Default RAG runtime resolving providers from Settings."""
    return RAGRuntime()


@router.post(
    "/chat/ask",
    response_model=ChatAskResponse,
    summary="Ask an evidence-grounded question across workspace papers",
)
def ask_question_route(
    payload: ChatAskRequest,
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    runtime: RAGRuntime = Depends(get_rag_runtime),
) -> ChatAskResponse:
    """Retrieve matching chunks, synthesize via Groq, verify citations, and store turn."""
    return ask_research_question(
        db,
        workspace=workspace,
        user=current_user,
        payload=payload,
        embedding_provider=runtime.embedding_provider,
        vector_store=runtime.vector_store,
        llm_provider=runtime.llm_provider,
    )


@router.get(
    "/conversations",
    response_model=list[ConversationSummaryResponse],
    summary="List research conversations for the current user in a workspace",
)
def list_conversations_route(
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Conversation]:
    """List user conversations in the workspace ordered by recent activity."""
    return list_workspace_conversations(
        db, workspace_id=workspace.id, user_id=current_user.id
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get a conversation with full message and citation history",
)
def get_conversation_route(
    conversation_id: uuid.UUID,
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    """Fetch conversation details and messages for the owning user."""
    return get_conversation_detail(
        db,
        workspace_id=workspace.id,
        user_id=current_user.id,
        conversation_id=conversation_id,
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
def delete_conversation_route(
    conversation_id: uuid.UUID,
    workspace: Workspace = Depends(require_workspace_access),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a conversation and all of its stored messages."""
    delete_conversation(
        db,
        workspace_id=workspace.id,
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
