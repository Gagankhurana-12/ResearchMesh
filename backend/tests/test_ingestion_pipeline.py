from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy import select

from app.api.routes.papers import IngestionRuntime, get_ingestion_runtime
from app.db.session import get_session_factory
from app.ingestion.pipeline import run_paper_ingestion
from app.models.paper import DocumentChunk, Paper
from app.retrieval.embeddings import EmbeddingProvider
from app.retrieval.vector_store import (
    ChunkVectorRecord,
    RetrievedVectorChunk,
    VectorStore,
)
from app.services.storage import LocalStorageBackend


class FakeEmbeddingProvider(EmbeddingProvider):
    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if self.should_fail:
            raise RuntimeError("Simulated OpenAI embedding outage")
        return [[float(len(t) % 7 + 1), 0.5, 0.25, 0.125] for t in texts]


class InMemoryVectorStore(VectorStore):
    def __init__(self) -> None:
        self.collection_size: int | None = None
        self.points: dict[str, ChunkVectorRecord] = {}

    def ensure_collection(self, vector_size: int) -> None:
        self.collection_size = vector_size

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
        allowed_papers = set(paper_ids) if paper_ids else None
        results: list[RetrievedVectorChunk] = []
        for rec in self.points.values():
            if rec.workspace_id != workspace_id:
                continue
            if allowed_papers is not None and rec.paper_id not in allowed_papers:
                continue
            results.append(
                RetrievedVectorChunk(
                    chunk_id=rec.chunk_id,
                    paper_id=rec.paper_id,
                    workspace_id=rec.workspace_id,
                    page_number=rec.page_number,
                    chunk_index=rec.chunk_index,
                    score=0.9,
                    content=rec.content,
                )
            )
        return results[:limit]

    def delete_by_paper_id(self, paper_id: uuid.UUID) -> None:
        to_remove = [
            pid for pid, rec in self.points.items() if rec.paper_id == paper_id
        ]
        for pid in to_remove:
            del self.points[pid]


def _make_pdf(pages: list[str], *, title: str | None = None, author: str | None = None) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(72, 72, 520, 750), text)
    meta = {}
    if title:
        meta["title"] = title
    if author:
        meta["author"] = author
    if meta:
        doc.set_metadata(meta)
    return doc.tobytes()


def _create_user_and_workspace(
    client: TestClient, email: str, workspace_name: str
) -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Test Researcher",
            "password": "StrongPassword123!",
        },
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
        json={"name": workspace_name},
        headers=headers,
    )
    assert ws.status_code == 201
    return headers, ws.json()["id"]


def test_upload_ingest_view_and_delete_paper_end_to_end(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = FakeEmbeddingProvider()
    vector_store = InMemoryVectorStore()

    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=embeddings,
        vector_store=vector_store,
    )

    headers, workspace_id = _create_user_and_workspace(
        db_client, "ingestor@example.com", "NLP Papers"
    )
    pdf_bytes = _make_pdf(
        [
            "Page 1: Empirical evaluation of dense passage retrieval.",
            "Page 2: Ablation study on chunk overlap and citation precision.",
        ],
        title="Dense Passage Retrieval Study",
        author="Grace Hopper",
    )

    upload_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/papers",
        files={"file": ("dpr_study.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert upload_res.status_code == 202
    uploaded_payload = upload_res.json()
    # Initial response must never report completed before ingestion runs
    assert uploaded_payload["status"] == "uploaded"
    assert uploaded_payload["title"] == "Dense Passage Retrieval Study"
    assert uploaded_payload["authors"] == ["Grace Hopper"]
    paper_id = uploaded_payload["id"]

    # After TestClient completes BackgroundTasks, paper should be completed
    status_res = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}/status",
        headers=headers,
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "completed"
    assert status_res.json()["page_count"] == 2
    assert status_res.json()["chunk_count"] == 2

    detail_res = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}",
        headers=headers,
    )
    assert detail_res.status_code == 200
    chunks = detail_res.json()["chunks"]
    assert len(chunks) == 2
    assert [c["page_number"] for c in chunks] == [1, 2]
    for chunk in chunks:
        assert chunk["paper_id"] == paper_id
        assert chunk["qdrant_point_id"] == chunk["id"]
        assert chunk["id"] in vector_store.points
        assert vector_store.points[chunk["id"]].page_number == chunk["page_number"]

    # Duplicate upload to same workspace must be rejected
    dup_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/papers",
        files={"file": ("dpr_study_copy.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert dup_res.status_code == 409

    # Calling ingestion directly again on a completed paper must be a safe no-op
    run_paper_ingestion(
        uuid.UUID(paper_id),
        storage=storage,
        embedding_provider=embeddings,
        vector_store=vector_store,
    )
    assert len(vector_store.points) == 2

    # List endpoint includes the paper
    list_res = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/papers", headers=headers
    )
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # Delete removes Qdrant points, stored PDF, Paper row, and DocumentChunk rows
    del_res = db_client.delete(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}", headers=headers
    )
    assert del_res.status_code == 204
    assert len(vector_store.points) == 0
    assert not storage.exists(
        f"workspaces/{workspace_id}/papers/{paper_id}/dpr_study.pdf"
    )
    assert (
        db_client.get(
            f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}", headers=headers
        ).status_code
        == 404
    )
    with get_session_factory()() as db:
        remaining_chunks = db.scalars(
            select(DocumentChunk).where(DocumentChunk.paper_id == uuid.UUID(paper_id))
        ).all()
        assert remaining_chunks == []


def test_ingestion_failure_and_safe_retry(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    failing_embeddings = FakeEmbeddingProvider(should_fail=True)
    vector_store = InMemoryVectorStore()

    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=failing_embeddings,
        vector_store=vector_store,
    )

    headers, workspace_id = _create_user_and_workspace(
        db_client, "retry@example.com", "Retry Lab"
    )
    pdf_bytes = _make_pdf(["Valid text that fails during embedding call."])

    upload_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/papers",
        files={"file": ("retry_paper.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert upload_res.status_code == 202
    paper_id = upload_res.json()["id"]

    status_res = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}/status",
        headers=headers,
    )
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "failed"
    assert "Simulated OpenAI embedding outage" in status_res.json()["error_message"]
    assert status_res.json()["chunk_count"] == 0
    assert len(vector_store.points) == 0

    # Switch to healthy embedding provider and retry
    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=FakeEmbeddingProvider(should_fail=False),
        vector_store=vector_store,
    )

    retry_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}/retry",
        headers=headers,
    )
    assert retry_res.status_code == 202
    assert retry_res.json()["status"] == "uploaded"

    final_status = db_client.get(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}/status",
        headers=headers,
    )
    assert final_status.json()["status"] == "completed"
    assert final_status.json()["chunk_count"] == 1
    assert len(vector_store.points) == 1

    # Retrying an already completed paper is rejected
    second_retry = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}/retry",
        headers=headers,
    )
    assert second_retry.status_code == 409


def test_unauthorized_user_cannot_access_workspace_papers(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    db_client.app.dependency_overrides[get_ingestion_runtime] = lambda: IngestionRuntime(
        storage=storage,
        embedding_provider=FakeEmbeddingProvider(),
        vector_store=InMemoryVectorStore(),
    )

    owner_headers, workspace_id = _create_user_and_workspace(
        db_client, "paperowner@example.com", "Owner Corpus"
    )
    other_headers, _ = _create_user_and_workspace(
        db_client, "outsider@example.com", "Other Corpus"
    )

    pdf_bytes = _make_pdf(["Confidential research draft."])
    upload_res = db_client.post(
        f"/api/v1/workspaces/{workspace_id}/papers",
        files={"file": ("secret.pdf", pdf_bytes, "application/pdf")},
        headers=owner_headers,
    )
    assert upload_res.status_code == 202
    paper_id = upload_res.json()["id"]

    assert (
        db_client.get(
            f"/api/v1/workspaces/{workspace_id}/papers", headers=other_headers
        ).status_code
        == 403
    )
    assert (
        db_client.get(
            f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}",
            headers=other_headers,
        ).status_code
        == 403
    )
    assert (
        db_client.post(
            f"/api/v1/workspaces/{workspace_id}/papers",
            files={"file": ("intrude.pdf", pdf_bytes, "application/pdf")},
            headers=other_headers,
        ).status_code
        == 403
    )
    assert (
        db_client.delete(
            f"/api/v1/workspaces/{workspace_id}/papers/{paper_id}",
            headers=other_headers,
        ).status_code
        == 403
    )

    with get_session_factory()() as db:
        paper = db.get(Paper, uuid.UUID(paper_id))
        assert paper is not None
