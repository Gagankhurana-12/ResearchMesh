import json
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pymupdf

from app.api.routes.chat import RAGRuntime, get_rag_runtime
from app.api.routes.papers import IngestionRuntime, get_ingestion_runtime
from app.db.session import get_session_factory
from app.llm.base import LLMMessage, LLMProvider, LLMResponse
from app.models.conversation import Message
from app.research.citation_verifier import verify_llm_response
from app.retrieval.context_builder import hydrate_and_assemble_context
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.vector_store import (
    ChunkVectorRecord,
    RetrievedVectorChunk,
    VectorStore,
)
from app.services.storage import LocalStorageBackend


class DeterministicEmbeddingProvider(EmbeddingProvider):
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.5, 0.5, 0.5, 0.5] for _ in texts]


class RecordingVectorStore(VectorStore):
    def __init__(self, *, return_empty_search: bool = False) -> None:
        self.points: dict[str, ChunkVectorRecord] = {}
        self.search_calls: list[dict[str, object]] = []
        self.return_empty_search = return_empty_search

    def ensure_collection(self, vector_size: int) -> None:
        return None

    def upsert_chunks(self, records: list[ChunkVectorRecord]) -> list[str]:
        for rec in records:
            self.points[str(rec.chunk_id)] = rec
        return [str(rec.chunk_id) for rec in records]

    def search_chunks(
        self,
        *,
        query_embedding: list[float],
        workspace_id: uuid.UUID,
        paper_ids: list[uuid.UUID] | None = None,
        limit: int = 8,
        score_threshold: float | None = None,
    ) -> list[RetrievedVectorChunk]:
        self.search_calls.append(
            {
                "workspace_id": workspace_id,
                "paper_ids": paper_ids,
                "limit": limit,
                "score_threshold": score_threshold,
            }
        )
        if self.return_empty_search:
            return []

        allowed = set(paper_ids) if paper_ids else None
        hits: list[RetrievedVectorChunk] = []
        for rec in self.points.values():
            if rec.workspace_id != workspace_id:
                continue
            if allowed is not None and rec.paper_id not in allowed:
                continue
            score = 0.45 if "Introductory background" in rec.content else 0.92
            hits.append(
                RetrievedVectorChunk(
                    chunk_id=rec.chunk_id,
                    paper_id=rec.paper_id,
                    workspace_id=rec.workspace_id,
                    page_number=rec.page_number,
                    chunk_index=rec.chunk_index,
                    score=score,
                    content=rec.content,
                )
            )
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:limit]

    def delete_by_paper_id(self, paper_id: uuid.UUID) -> None:
        for pid in [k for k, v in self.points.items() if v.paper_id == paper_id]:
            del self.points[pid]


class StubLLMProvider(LLMProvider):
    def __init__(self, responder) -> None:
        self.responder = responder
        self.recorded_calls: list[list[LLMMessage]] = []

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int = 1200,
        json_mode: bool = False,
    ) -> LLMResponse:
        self.recorded_calls.append(messages)
        content = self.responder(messages)
        return LLMResponse(content=content, model="llama-3.3-70b-versatile")


def _make_pdf(pages: list[str], *, title: str, author: str) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 750), text)
    doc.set_metadata({"title": title, "author": author})
    return doc.tobytes()


def _setup_user_and_workspace(
    client: TestClient, email: str, name: str
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    ws = client.post(
        "/api/v1/workspaces",
        json={"name": f"{name} Workspace"},
        headers=headers,
    )
    assert ws.status_code == 201
    return headers, ws.json()["id"]


def _upload_paper(
    client: TestClient,
    headers: dict[str, str],
    workspace_id: str,
    filename: str,
    pages: list[str],
    title: str,
    author: str,
) -> str:
    pdf_bytes = _make_pdf(pages, title=title, author=author)
    res = client.post(
        f"/api/v1/workspaces/{workspace_id}/papers",
        files={"file": (filename, pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert res.status_code == 202
    return res.json()["id"]


def test_multi_paper_query_returns_verified_citations_and_persists_history(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()

    def _multi_paper_responder(messages: list[LLMMessage]) -> str:
        return json.dumps(
            {
                "answer": "Dense retrieval improves recall [S1], while reranking improves citation precision [S2].",
                "cited_source_ids": ["S1", "S2"],
                "supporting_quotes": {
                    "S1": "Dense retrieval raises top-10 recall to 91%.",
                    "S2": "Cross-encoder reranking boosts precision to 88%.",
                },
                "insufficient_evidence": False,
                "confidence": "high",
                "evidence_assessment": "Directly supported by both retrieved papers.",
            }
        )

    llm = StubLLMProvider(_multi_paper_responder)
    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=embeddings,
        vector_store=vector_store,
    )
    db_client.app.dependency_overrides[get_rag_runtime] = lambda: RAGRuntime(
        embedding_provider=embeddings,
        vector_store=vector_store,
        llm_provider=llm,
    )

    headers, workspace_id = _setup_user_and_workspace(
        db_client, "rag@example.com", "RAG Researcher"
    )
    paper_a = _upload_paper(
        db_client,
        headers,
        workspace_id,
        "paper_a.pdf",
        ["Dense retrieval raises top-10 recall to 91%."],
        title="Dense Retrieval Paper",
        author="Alice Smith",
    )
    paper_b = _upload_paper(
        db_client,
        headers,
        workspace_id,
        "paper_b.pdf",
        ["Introductory background.", "Cross-encoder reranking boosts precision to 88%."],
        title="Reranking Faithfulness Paper",
        author="Bob Jones",
    )

    ask_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/chat/ask",
        json={"question": "How do dense retrieval and reranking compare?"},
        headers=headers,
    )
    assert ask_res.status_code == 200
    body = ask_res.json()
    assert body["insufficient_evidence"] is False
    assert body["confidence"] == "high"
    assert len(body["citations"]) == 2

    cited_paper_ids = {c["paper_id"] for c in body["citations"]}
    assert cited_paper_ids == {paper_a, paper_b}
    cited_titles = {c["paper_title"] for c in body["citations"]}
    assert cited_titles == {"Dense Retrieval Paper", "Reranking Faithfulness Paper"}

    pages_by_paper = {c["paper_id"]: c["page_number"] for c in body["citations"]}
    assert pages_by_paper[paper_a] == 1
    assert pages_by_paper[paper_b] == 2
    assert len(body["papers_used"]) == 2

    # Follow-up question reuses conversation and passes history to LLM
    conv_id = body["conversation_id"]
    followup_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/chat/ask",
        json={
            "question": "Which metric improved in the second paper?",
            "conversation_id": conv_id,
        },
        headers=headers,
    )
    assert followup_res.status_code == 200
    assert followup_res.json()["conversation_id"] == conv_id
    # Second LLM call should contain system + 2 prior history messages + current user prompt
    assert len(llm.recorded_calls[1]) == 4
    assert llm.recorded_calls[1][1].role == "user"
    assert llm.recorded_calls[1][2].role == "assistant"

    # List & inspect conversation history
    list_conv = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/conversations", headers=headers
    )
    assert list_conv.status_code == 200
    assert len(list_conv.json()) == 1

    detail_conv = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/conversations/{conv_id}",
        headers=headers,
    )
    assert detail_conv.status_code == 200
    messages = detail_conv.json()["messages"]
    assert len(messages) == 4
    assert messages[1]["citations"] is not None
    assert messages[1]["insufficient_evidence"] is False

    del_conv = db_client.delete(
        f"/api/v1/workspaces/{workspace_id}/conversations/{conv_id}",
        headers=headers,
    )
    assert del_conv.status_code == 204


def test_retrieval_filters_by_workspace_and_selected_paper_ids(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()
    llm = StubLLMProvider(
        lambda _: json.dumps(
            {
                "answer": "Only paper A reports latency of 12 ms [S1].",
                "cited_source_ids": ["S1"],
                "insufficient_evidence": False,
                "confidence": "high",
                "evidence_assessment": "Filtered to paper A.",
            }
        )
    )

    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=embeddings,
        vector_store=vector_store,
    )
    db_client.app.dependency_overrides[get_rag_runtime] = lambda: RAGRuntime(
        embedding_provider=embeddings,
        vector_store=vector_store,
        llm_provider=llm,
    )

    headers1, ws1 = _setup_user_and_workspace(db_client, "u1@example.com", "User One")
    headers2, ws2 = _setup_user_and_workspace(db_client, "u2@example.com", "User Two")

    paper_a = _upload_paper(
        db_client,
        headers1,
        ws1,
        "a.pdf",
        ["Paper A latency is 12 ms."],
        title="Paper A",
        author="Author A",
    )
    _upload_paper(
        db_client,
        headers1,
        ws1,
        "b.pdf",
        ["Paper B latency is 45 ms."],
        title="Paper B",
        author="Author B",
    )
    paper_c = _upload_paper(
        db_client,
        headers2,
        ws2,
        "c.pdf",
        ["Paper C belongs to workspace 2."],
        title="Paper C",
        author="Author C",
    )

    res = db_client.post(
        f"/api/v1/workspaces/{ws1}/chat/ask",
        json={"question": "What is the latency?", "paper_ids": [paper_a]},
        headers=headers1,
    )
    assert res.status_code == 200
    assert len(res.json()["citations"]) == 1
    assert res.json()["citations"][0]["paper_id"] == paper_a

    last_search = vector_store.search_calls[-1]
    assert last_search["workspace_id"] == uuid.UUID(ws1)
    assert last_search["paper_ids"] == [uuid.UUID(paper_a)]

    # Passing a paper_id from another workspace is rejected with 404
    cross_ws_res = db_client.post(
        f"/api/v1/workspaces/{ws1}/chat/ask",
        json={"question": "Leak check", "paper_ids": [paper_c]},
        headers=headers1,
    )
    assert cross_ws_res.status_code == 404

    # User 2 cannot read User 1's conversation
    conv_id = res.json()["conversation_id"]
    assert (
        db_client.get(
            f"/api/v1/workspaces/{ws1}/conversations/{conv_id}", headers=headers2
        ).status_code
        == 403
    )


def test_citation_verification_strips_arbitrary_or_hallucinated_citations(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()

    def _hallucinating_llm(_: list[LLMMessage]) -> str:
        return json.dumps(
            {
                "answer": "Verified claim [S1] and fabricated claim [S99] [chunk_fake].",
                "cited_source_ids": ["S1", "S99", "arbitrary-citation-id"],
                "supporting_quotes": {
                    "S1": "Not actually in the text so fallback excerpt should be used.",
                    "S99": "Fake excerpt.",
                },
                "insufficient_evidence": False,
                "confidence": "medium",
                "evidence_assessment": "Mixed citations.",
            }
        )

    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=embeddings,
        vector_store=vector_store,
    )
    db_client.app.dependency_overrides[get_rag_runtime] = lambda: RAGRuntime(
        embedding_provider=embeddings,
        vector_store=vector_store,
        llm_provider=StubLLMProvider(_hallucinating_llm),
    )

    headers, ws_id = _setup_user_and_workspace(
        db_client, "verify@example.com", "Verifier"
    )
    paper_id = _upload_paper(
        db_client,
        headers,
        ws_id,
        "verified.pdf",
        ["Actual evidence from page one confirms accuracy is 94%."],
        title="Verified Paper",
        author="Dr. Check",
    )

    res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/chat/ask",
        json={"question": "What is the accuracy?"},
        headers=headers,
    )
    assert res.status_code == 200
    payload = res.json()
    assert "[S99]" not in payload["answer"]
    assert "[chunk_fake]" not in payload["answer"]
    assert "[S1]" in payload["answer"]
    assert len(payload["citations"]) == 1
    assert payload["citations"][0]["paper_id"] == paper_id
    assert "94%" in payload["citations"][0]["supporting_excerpt"]

    # Direct unit test: if LLM cites ONLY fabricated IDs, insufficient_evidence flips True
    fake_only = json.dumps(
        {
            "answer": "Unsupported statement [S99].",
            "cited_source_ids": ["S99", "made-up-id"],
            "insufficient_evidence": False,
            "confidence": "high",
        }
    )
    from app.retrieval.context_builder import RetrievedSource

    src = RetrievedSource(
        source_tag="S1",
        chunk_id=uuid.uuid4(),
        paper_id=uuid.uuid4(),
        paper_title="Real Paper",
        authors=None,
        publication_year=None,
        page_number=1,
        chunk_index=0,
        content="Real chunk content.",
        token_count=4,
        score=0.9,
    )
    verified = verify_llm_response(fake_only, {"S1": src})
    assert verified.citations == []
    assert verified.insufficient_evidence is True
    assert verified.confidence == "low"
    assert "S99" in verified.rejected_citation_ids


def test_insufficient_evidence_when_no_papers_or_no_hits(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    empty_vector_store = RecordingVectorStore(return_empty_search=True)
    llm = StubLLMProvider(lambda _: "{}")

    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=embeddings,
        vector_store=empty_vector_store,
    )
    db_client.app.dependency_overrides[get_rag_runtime] = lambda: RAGRuntime(
        embedding_provider=embeddings,
        vector_store=empty_vector_store,
        llm_provider=llm,
    )

    headers, ws_id = _setup_user_and_workspace(
        db_client, "empty@example.com", "Empty Lab"
    )

    # Case 1: Workspace has zero completed papers
    no_papers_res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/chat/ask",
        json={"question": "What do the papers conclude?"},
        headers=headers,
    )
    assert no_papers_res.status_code == 200
    assert no_papers_res.json()["insufficient_evidence"] is True
    assert no_papers_res.json()["citations"] == []
    assert no_papers_res.json()["papers_used"] == []
    assert len(llm.recorded_calls) == 0

    # Case 2: Paper exists, but Qdrant returns zero relevant hits
    _upload_paper(
        db_client,
        headers,
        ws_id,
        "unrelated.pdf",
        ["Quantum error correction lattice thresholds."],
        title="Quantum Paper",
        author="Q. Researcher",
    )
    no_hits_res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/chat/ask",
        json={"question": "What is the capital of France?"},
        headers=headers,
    )
    assert no_hits_res.status_code == 200
    assert no_hits_res.json()["insufficient_evidence"] is True
    assert no_hits_res.json()["citations"] == []
    assert len(llm.recorded_calls) == 0


def test_context_builder_respects_token_budget(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()
    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=embeddings,
        vector_store=vector_store,
    )

    headers, ws_id = _setup_user_and_workspace(
        db_client, "budget@example.com", "Budget Lab"
    )
    _upload_paper(
        db_client,
        headers,
        ws_id,
        "budget.pdf",
        [
            "Page 1: " + ("alpha beta gamma delta " * 30),
            "Page 2: " + ("epsilon zeta eta theta " * 30),
        ],
        title="Token Budget Paper",
        author="T. Counter",
    )

    hits = vector_store.search_chunks(
        query_embedding=[0.5, 0.5, 0.5, 0.5],
        workspace_id=uuid.UUID(ws_id),
        limit=10,
    )
    assert len(hits) >= 2

    with get_session_factory()() as db:
        assembled = hydrate_and_assemble_context(
            db,
            workspace_id=uuid.UUID(ws_id),
            vector_hits=hits,
            history=[Message(conversation_id=uuid.uuid4(), role="user", content="Hi")],
            max_context_tokens=220,
            max_history_turns=4,
            max_history_tokens=200,
        )

    assert len(assembled.sources) == 1
    assert assembled.total_context_tokens <= 260
