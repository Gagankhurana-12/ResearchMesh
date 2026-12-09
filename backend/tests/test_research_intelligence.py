import json
from pathlib import Path
import re
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.routes.chat import RAGRuntime, get_rag_runtime
from app.api.routes.papers import IngestionRuntime, get_ingestion_runtime
from app.db.session import get_session_factory
from app.llm.base import LLMMessage
from app.models.research import PaperInsight, ResearchAnalysis
from app.services.storage import LocalStorageBackend
from tests.test_rag_assistant import (
    DeterministicEmbeddingProvider,
    RecordingVectorStore,
    StubLLMProvider,
    _setup_user_and_workspace,
    _upload_paper,
)


def _extract_source_tags_by_paper(prompt_text: str) -> dict[str, list[str]]:
    """Inspect prompt source headers to map paper_id -> [S1, S2, ...]."""
    mapping: dict[str, list[str]] = {}
    pattern = re.compile(
        r"\[(S\d+)\]\s+Paper Title:\s+.*?\|\s+Paper ID:\s+([0-9a-f-]+)\s+\|\s+Page:\s+(\d+)",
        re.IGNORECASE,
    )
    for tag, pid, _page in pattern.findall(prompt_text):
        mapping.setdefault(pid, []).append(tag)
    return mapping


def test_paper_comparison_verifies_citations_and_rejects_ungrounded_claims(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()

    def _compare_responder(messages: list[LLMMessage]) -> str:
        prompt = messages[-1].content
        by_paper = _extract_source_tags_by_paper(prompt)
        pids = list(by_paper.keys())
        p1, p2 = pids[0], pids[1]
        s1 = by_paper[p1][0]
        s2 = by_paper[p2][0]

        return json.dumps(
            {
                "papers": [
                    {
                        "paper_id": p1,
                        "research_objectives": {
                            "summary": "Evaluate sparse vs dense retrieval.",
                            "cited_source_ids": [s1],
                            "insufficient_evidence": False,
                        },
                        "methodologies": {
                            "summary": "Bi-encoder training.",
                            "cited_source_ids": [s1],
                            "insufficient_evidence": False,
                        },
                        "datasets": {
                            "summary": "MS MARCO benchmark.",
                            "cited_source_ids": [s1],
                            "insufficient_evidence": False,
                        },
                        "findings": {
                            # Deliberately inject cross-paper tag s2 and fake tag S99 -> must be rejected for p1!
                            "summary": "Improves recall significantly.",
                            "cited_source_ids": [s2, "S99"],
                            "insufficient_evidence": False,
                        },
                        "limitations": {
                            "summary": "High index memory footprint.",
                            "cited_source_ids": [s1],
                            "insufficient_evidence": False,
                        },
                    },
                    {
                        "paper_id": p2,
                        "research_objectives": {
                            "summary": "Optimize cross-encoder reranking latency.",
                            "cited_source_ids": [s2],
                            "insufficient_evidence": False,
                        },
                        "methodologies": {
                            "summary": "Distilled cross-encoder.",
                            "cited_source_ids": [s2],
                            "insufficient_evidence": False,
                        },
                        "datasets": {
                            "summary": "BEIR suite.",
                            "cited_source_ids": [s2],
                            "insufficient_evidence": False,
                        },
                        "findings": {
                            "summary": "Achieves 89% precision at 15 ms.",
                            "cited_source_ids": [s2],
                            "insufficient_evidence": False,
                        },
                        "limitations": {
                            "summary": "Sensitive to domain shift.",
                            "cited_source_ids": [s2],
                            "insufficient_evidence": False,
                        },
                    },
                ],
                "similarities": [
                    {
                        "point": "Both papers evaluate neural information retrieval quality.",
                        "cited_source_ids": [s1, s2],
                    },
                    {
                        "point": "Fabricated similarity without valid citation.",
                        "cited_source_ids": ["S99"],
                    },
                ],
                "differences": [
                    {
                        "point": "Paper 1 uses a bi-encoder while Paper 2 uses a distilled cross-encoder.",
                        "cited_source_ids": [s1, s2],
                    }
                ],
                "evidence_assessment": "Grounded across both selected papers.",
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
        llm_provider=StubLLMProvider(_compare_responder),
    )

    headers, ws_id = _setup_user_and_workspace(
        db_client, "compare@example.com", "Comparator"
    )
    paper_1 = _upload_paper(
        db_client,
        headers,
        ws_id,
        "p1.pdf",
        ["Objective: evaluate sparse vs dense retrieval on MS MARCO using bi-encoder. Memory footprint is high."],
        title="Bi-Encoder Retrieval",
        author="A. Author",
    )
    paper_2 = _upload_paper(
        db_client,
        headers,
        ws_id,
        "p2.pdf",
        ["Objective: optimize cross-encoder reranking on BEIR with 89% precision at 15 ms. Sensitive to domain shift."],
        title="Distilled Cross-Encoder",
        author="B. Author",
    )

    # Validation: fewer than 2 distinct papers rejected
    invalid_single = db_client.post(
        f"/api/v1/workspaces/{ws_id}/research/compare",
        json={"paper_ids": [paper_1, paper_1]},
        headers=headers,
    )
    assert invalid_single.status_code == 422

    res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/research/compare",
        json={"paper_ids": [paper_1, paper_2]},
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["insufficient_evidence"] is False
    assert len(body["papers"]) == 2

    entry_by_id = {entry["paper_id"]: entry for entry in body["papers"]}
    # Cross-paper/fake citation in paper_1's findings must be rejected!
    assert entry_by_id[paper_1]["findings"]["insufficient_evidence"] is True
    assert entry_by_id[paper_1]["findings"]["citations"] == []
    assert entry_by_id[paper_1]["methodologies"]["citations"][0]["paper_id"] == paper_1
    assert entry_by_id[paper_1]["methodologies"]["citations"][0]["page_number"] == 1

    # Fabricated similarity with [S99] must be dropped
    assert len(body["similarities"]) == 1
    assert len(body["differences"]) == 1
    assert len(body["similarities"][0]["citations"]) == 2

    with get_session_factory()() as db:
        saved = db.get(ResearchAnalysis, uuid.UUID(body["analysis_id"]))
        assert saved is not None
        assert saved.analysis_type == "comparison"


def test_gap_discovery_separates_evidence_from_hypotheses_and_blocks_global_novelty(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()

    def _gap_responder(messages: list[LLMMessage]) -> str:
        by_paper = _extract_source_tags_by_paper(messages[-1].content)
        tags = [tags_list[0] for tags_list in by_paper.values()]
        s1, s2 = tags[0], tags[1]

        return json.dumps(
            {
                "extracted_evidence": {
                    "repeatedly_studied_areas": [
                        {
                            "statement": "Both papers focus on English retrieval benchmarks.",
                            "cited_source_ids": [s1, s2],
                        },
                        {
                            "statement": "Ungrounded claim that should be dropped.",
                            "cited_source_ids": ["S999"],
                        },
                    ],
                    "methodological_limitations": [
                        {
                            "statement": "Small evaluation sample sizes are noted.",
                            "cited_source_ids": [s1],
                        }
                    ],
                    "conflicting_findings": [
                        {
                            "statement": "Paper 1 reports latency drops while Paper 2 reports latency overhead.",
                            "cited_source_ids": [s1, s2],
                        }
                    ],
                },
                "ai_hypotheses": {
                    "underexplored_topics": [
                        {
                            "hypothesis": "Multilingual medical retrieval appears globally novel and never been studied anywhere.",
                            "rationale": "Only English benchmarks appear in these papers.",
                            "cited_source_ids": [s1, s2],
                        }
                    ],
                    "potential_future_directions": [
                        {
                            "hypothesis": "Benchmark hybrid sparse-dense fusion under domain shift.",
                            "rationale": "Addresses domain sensitivity observed in the collection.",
                            "cited_source_ids": [s2],
                        }
                    ],
                },
                "evidence_assessment": "Grounded across two uploaded papers.",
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
        llm_provider=StubLLMProvider(_gap_responder),
    )

    headers, ws_id = _setup_user_and_workspace(db_client, "gaps@example.com", "Gap Lab")
    _upload_paper(
        db_client,
        headers,
        ws_id,
        "gap1.pdf",
        ["Evaluated on English datasets with small sample size; latency drops to 10 ms."],
        title="Gap Paper 1",
        author="Author 1",
    )
    _upload_paper(
        db_client,
        headers,
        ws_id,
        "gap2.pdf",
        ["Evaluated on English retrieval benchmarks; cross-encoder adds latency overhead under domain shift."],
        title="Gap Paper 2",
        author="Author 2",
    )

    res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/research/gaps",
        json={},
        headers=headers,
    )
    assert res.status_code == 200
    body = res.json()

    # Collection scope notice must explicitly disclaim global novelty
    assert "does not establish global novelty" in body["collection_scope_notice"]

    # Extracted evidence is explicitly labeled and ungrounded claims dropped
    repeated = body["extracted_evidence"]["repeatedly_studied_areas"]
    assert len(repeated) == 1
    assert repeated[0]["kind"] == "extracted_evidence"
    assert len(repeated[0]["citations"]) == 2
    assert body["extracted_evidence"]["methodological_limitations"][0]["kind"] == "extracted_evidence"
    assert body["extracted_evidence"]["conflicting_findings"][0]["kind"] == "extracted_evidence"

    # AI hypotheses are explicitly labeled and global novelty overclaims sanitized
    underexplored = body["ai_hypotheses"]["underexplored_topics"]
    assert len(underexplored) == 1
    assert underexplored[0]["kind"] == "ai_generated_hypothesis"
    assert "globally novel" not in underexplored[0]["hypothesis"].lower()
    assert "never been studied anywhere" not in underexplored[0]["hypothesis"].lower()
    assert "workspace collection" in underexplored[0]["hypothesis"].lower()
    assert (
        body["ai_hypotheses"]["potential_future_directions"][0]["kind"]
        == "ai_generated_hypothesis"
    )


def test_paper_insights_generation_persistence_and_refresh(
    db_client: TestClient, tmp_path: Path
) -> None:
    storage = LocalStorageBackend(tmp_path / "uploads")
    embeddings = DeterministicEmbeddingProvider()
    vector_store = RecordingVectorStore()

    def _insights_responder(messages: list[LLMMessage]) -> str:
        return json.dumps(
            {
                "research_problem": {
                    "summary": "Addressing citation hallucinations in multi-paper QA.",
                    "cited_source_ids": ["S1"],
                    "insufficient_evidence": False,
                },
                "objectives": {
                    "summary": "Verify every citation against stored chunk IDs.",
                    "cited_source_ids": ["S1"],
                    "insufficient_evidence": False,
                },
                "methodology": {
                    "summary": "Closed-vocabulary tag verification with PostgreSQL hydration.",
                    "cited_source_ids": ["S1"],
                    "insufficient_evidence": False,
                },
                "key_findings": {
                    "summary": "Reduces fabricated citations to 0% in benchmarks.",
                    "cited_source_ids": ["S1"],
                    "insufficient_evidence": False,
                },
                "limitations": {
                    "summary": "Evaluated on English PDFs only.",
                    "cited_source_ids": ["S1"],
                    "insufficient_evidence": False,
                },
                "future_work": {
                    "summary": "Extend verification to scanned OCR tables.",
                    "cited_source_ids": ["S1"],
                    "insufficient_evidence": False,
                },
            }
        )

    llm = StubLLMProvider(_insights_responder)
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

    headers, ws_id = _setup_user_and_workspace(
        db_client, "insights@example.com", "Insights Lab"
    )
    paper_id = _upload_paper(
        db_client,
        headers,
        ws_id,
        "insights.pdf",
        ["This paper tackles citation hallucinations using closed-vocabulary verification on English PDFs, achieving 0% fake citations. Future work covers OCR tables."],
        title="Citation Verification Paper",
        author="Dr. Grounded",
    )

    # GET before generation -> 404
    before_res = db_client.get(
        f"/api/v1/workspaces/{ws_id}/papers/{paper_id}/insights",
        headers=headers,
    )
    assert before_res.status_code == 404

    # First POST generates and stores in PostgreSQL
    gen_res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/papers/{paper_id}/insights",
        json={"force_refresh": False},
        headers=headers,
    )
    assert gen_res.status_code == 200
    body = gen_res.json()
    assert body["paper_id"] == paper_id
    assert body["insufficient_evidence"] is False
    assert body["research_problem"]["citations"][0]["page_number"] == 1
    assert len(llm.recorded_calls) == 1

    # Second POST without force_refresh returns cached DB insight without re-calling LLM
    cached_res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/papers/{paper_id}/insights",
        json={"force_refresh": False},
        headers=headers,
    )
    assert cached_res.status_code == 200
    assert cached_res.json()["id"] == body["id"]
    assert len(llm.recorded_calls) == 1

    # GET returns stored insight
    get_res = db_client.get(
        f"/api/v1/workspaces/{ws_id}/papers/{paper_id}/insights",
        headers=headers,
    )
    assert get_res.status_code == 200
    assert get_res.json()["key_findings"]["summary"] == body["key_findings"]["summary"]

    # force_refresh=True calls LLM again and updates DB row
    refresh_res = db_client.post(
        f"/api/v1/workspaces/{ws_id}/papers/{paper_id}/insights",
        json={"force_refresh": True},
        headers=headers,
    )
    assert refresh_res.status_code == 200
    assert len(llm.recorded_calls) == 2

    with get_session_factory()() as db:
        row = db.scalar(
            select(PaperInsight).where(PaperInsight.paper_id == uuid.UUID(paper_id))
        )
        assert row is not None
        assert row.model_name == "llama-3.3-70b-versatile"


def test_research_intelligence_enforces_workspace_access(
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
    db_client.app.dependency_overrides[get_rag_runtime] = lambda: RAGRuntime(
        embedding_provider=embeddings,
        vector_store=vector_store,
        llm_provider=StubLLMProvider(lambda _: "{}"),
    )

    owner_headers, ws_id = _setup_user_and_workspace(
        db_client, "ri_owner@example.com", "RI Owner"
    )
    outsider_headers, _ = _setup_user_and_workspace(
        db_client, "ri_outsider@example.com", "RI Outsider"
    )
    p1 = _upload_paper(
        db_client, owner_headers, ws_id, "r1.pdf", ["Text 1"], title="R1", author="A"
    )
    p2 = _upload_paper(
        db_client, owner_headers, ws_id, "r2.pdf", ["Text 2"], title="R2", author="B"
    )

    assert (
        db_client.post(
            f"/api/v1/workspaces/{ws_id}/research/compare",
            json={"paper_ids": [p1, p2]},
            headers=outsider_headers,
        ).status_code
        == 403
    )
    assert (
        db_client.post(
            f"/api/v1/workspaces/{ws_id}/research/gaps",
            json={},
            headers=outsider_headers,
        ).status_code
        == 403
    )
    assert (
        db_client.post(
            f"/api/v1/workspaces/{ws_id}/papers/{p1}/insights",
            json={},
            headers=outsider_headers,
        ).status_code
        == 403
    )
