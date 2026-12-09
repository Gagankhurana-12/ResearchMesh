import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";

function renderAt(initialPath: string) {
  return render(
    <ToastProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialPath]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </ToastProvider>,
  );
}

const SAMPLE_USER = {
  id: "user-1",
  email: "ada@example.com",
  full_name: "Ada Lovelace",
  is_active: true,
  created_at: "2026-12-01T10:00:00Z",
};

const SAMPLE_WORKSPACE = {
  id: "ws-1",
  name: "Quantum ML Lab",
  description: "Papers on variational circuits",
  owner_id: "user-1",
  role: "owner",
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

const PAPER_1 = {
  id: "paper-1",
  workspace_id: "ws-1",
  uploaded_by_id: "user-1",
  title: "Dense Retrieval Benchmarks",
  authors: ["Alice Researcher"],
  publication_year: 2025,
  abstract: null,
  filename: "dense_retrieval.pdf",
  storage_backend: "local",
  file_size_bytes: 20480,
  page_count: 4,
  chunk_count: 6,
  status: "completed" as const,
  error_message: null,
  processed_at: "2026-12-02T10:00:00Z",
  created_at: "2026-12-02T09:58:00Z",
  updated_at: "2026-12-02T10:00:00Z",
};

const PAPER_2 = {
  ...PAPER_1,
  id: "paper-2",
  title: "Cross-Encoder Reranking",
  filename: "reranking.pdf",
};

const CITATION_1 = {
  source_tag: "S1",
  chunk_id: "chunk-11111111-1111-1111-1111-111111111111",
  paper_id: "paper-1",
  paper_title: "Dense Retrieval Benchmarks",
  page_number: 2,
  supporting_excerpt: "Dense bi-encoders achieved 91% top-10 recall.",
  similarity_score: 0.91,
};

const CITATION_2 = {
  source_tag: "S2",
  chunk_id: "chunk-22222222-2222-2222-2222-222222222222",
  paper_id: "paper-2",
  paper_title: "Cross-Encoder Reranking",
  page_number: 3,
  supporting_excerpt: "Cross-encoder reranking improved precision by 12%.",
  similarity_score: 0.89,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("ResearchMesh End-to-End Frontend Flows", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("redirects unauthenticated users to login and supports landing -> register -> workspace creation", async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "healthy",
          service: "ResearchMesh API",
          version: "0.1.0",
          environment: "test",
          timestamp: "2026-12-09T12:00:00Z",
          database: {
            status: "connected",
            connected: true,
            latency_ms: 1.5,
            message: "PostgreSQL connection verified.",
          },
        });
      }
      if (url.endsWith("/auth/register") && method === "POST") {
        return jsonResponse(SAMPLE_USER, 201);
      }
      if (url.endsWith("/auth/login") && method === "POST") {
        return jsonResponse({
          access_token: "jwt-token-123",
          token_type: "bearer",
          expires_in: 3600,
          user: SAMPLE_USER,
        });
      }
      if (url.endsWith("/auth/me")) {
        return jsonResponse(SAMPLE_USER);
      }
      if (url.endsWith("/workspaces") && method === "GET") {
        return jsonResponse([]);
      }
      if (url.endsWith("/workspaces") && method === "POST") {
        return jsonResponse(SAMPLE_WORKSPACE, 201);
      }
      if (url.endsWith("/workspaces/ws-1") && method === "GET") {
        return jsonResponse(SAMPLE_WORKSPACE);
      }
      if (url.endsWith("/workspaces/ws-1/papers")) {
        return jsonResponse([PAPER_1, PAPER_2]);
      }
      if (url.endsWith("/workspaces/ws-1/conversations")) {
        return jsonResponse([]);
      }
      return jsonResponse({ error: { code: "not_found", message: "Not found" } }, 404);
    });

    // 1. Protected route redirects to /login
    const { unmount } = renderAt("/workspaces");
    expect(await screen.findByText(/sign in to your account/i)).toBeInTheDocument();
    unmount();

    // 2. Landing -> Create Account -> Workspace Creation -> Workspace Dashboard
    const user = userEvent.setup();
    renderAt("/");
    expect(
      await screen.findByText(/interrogate your research library/i),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: /create account/i }));
    expect(
      await screen.findByRole("heading", { name: /create your account/i }),
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText(/full name/i), "Ada Lovelace");
    await user.type(screen.getByLabelText(/email address/i), "ada@example.com");
    await user.type(screen.getByLabelText(/password/i), "StrongPassword123!");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(
      await screen.findByRole("heading", { name: /your workspaces/i }),
    ).toBeInTheDocument();

    await user.type(screen.getByLabelText(/workspace name/i), "Quantum ML Lab");
    await user.click(screen.getByRole("button", { name: /create workspace/i }));

    expect(
      await screen.findByRole("heading", { name: /quantum ml lab/i }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/indexed & ready/i)).toBeInTheDocument();
  });

  it("handles expired JWT session (401) and redirects to login", async () => {
    localStorage.setItem("researchmesh_access_token", "expired-jwt");
    let calls = 0;

    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse(SAMPLE_USER);
      }
      if (url.endsWith("/workspaces")) {
        calls += 1;
        return jsonResponse(
          {
            error: {
              code: "unauthorized",
              message: "Invalid or expired access token.",
            },
          },
          401,
        );
      }
      return jsonResponse({}, 404);
    });

    renderAt("/workspaces");
    expect(await screen.findByText(/sign in to your account/i)).toBeInTheDocument();
    expect(
      screen.getByText(/your previous session expired/i),
    ).toBeInTheDocument();
    expect(calls).toBeGreaterThanOrEqual(1);
  });

  it("uploads PDF with real XHR progress and inspects paper detail & insights", async () => {
    localStorage.setItem("researchmesh_access_token", "valid-jwt");

    class MockXHR {
      upload: { onprogress: ((e: ProgressEvent) => void) | null } = {
        onprogress: null,
      };
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      status = 202;
      responseText = JSON.stringify({
        ...PAPER_1,
        id: "paper-new",
        status: "uploaded",
        chunk_count: 0,
      });
      open() {}
      setRequestHeader() {}
      send() {
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 50,
          total: 100,
        } as ProgressEvent);
        this.upload.onprogress?.({
          lengthComputable: true,
          loaded: 100,
          total: 100,
        } as ProgressEvent);
        this.onload?.();
      }
    }
    vi.stubGlobal("XMLHttpRequest", MockXHR);

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (url.endsWith("/auth/me")) return jsonResponse(SAMPLE_USER);
      if (url.endsWith("/workspaces/ws-1")) return jsonResponse(SAMPLE_WORKSPACE);
      if (url.endsWith("/workspaces/ws-1/papers/paper-new")) {
        return jsonResponse({
          ...PAPER_1,
          id: "paper-new",
          status: "completed",
          chunks: [
            {
              id: CITATION_1.chunk_id,
              paper_id: "paper-new",
              page_number: 2,
              chunk_index: 0,
              content: CITATION_1.supporting_excerpt,
              token_count: 12,
              qdrant_point_id: CITATION_1.chunk_id,
              created_at: "2026-12-09T12:00:00Z",
            },
          ],
        });
      }
      if (url.endsWith("/workspaces/ws-1/papers/paper-new/insights") && method === "GET") {
        return jsonResponse(
          { error: { code: "not_found", message: "Not generated yet" } },
          404,
        );
      }
      if (url.endsWith("/workspaces/ws-1/papers/paper-new/insights") && method === "POST") {
        return jsonResponse({
          id: "insight-1",
          paper_id: "paper-new",
          workspace_id: "ws-1",
          paper_title: PAPER_1.title,
          authors: PAPER_1.authors,
          research_problem: {
            summary: "Improving top-10 retrieval recall.",
            citations: [CITATION_1],
            insufficient_evidence: false,
          },
          objectives: {
            summary: "Benchmark dense bi-encoders.",
            citations: [CITATION_1],
            insufficient_evidence: false,
          },
          methodology: {
            summary: "Contrastive training.",
            citations: [CITATION_1],
            insufficient_evidence: false,
          },
          key_findings: {
            summary: "91% recall achieved.",
            citations: [CITATION_1],
            insufficient_evidence: false,
          },
          limitations: {
            summary: "Evaluated on English queries only.",
            citations: [CITATION_1],
            insufficient_evidence: false,
          },
          future_work: {
            summary: "Explore multilingual retrieval.",
            citations: [CITATION_1],
            insufficient_evidence: false,
          },
          citations: [CITATION_1],
          insufficient_evidence: false,
          model_name: "llama-3.3-70b-versatile",
          created_at: "2026-12-09T12:00:00Z",
          updated_at: "2026-12-09T12:00:00Z",
        });
      }
      return jsonResponse({}, 404);
    });

    const user = userEvent.setup();
    renderAt("/workspaces/ws-1/upload");

    const fileInput = await screen.findByLabelText(/choose pdf file/i);
    const pdfFile = new File(["%PDF-1.7 sample"], "dense_retrieval.pdf", {
      type: "application/pdf",
    });
    await user.upload(fileInput, pdfFile);
    await user.click(
      screen.getByRole("button", { name: /upload & start ingestion/i }),
    );

    expect(
      await screen.findByRole("heading", { name: /structured paper insights/i }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /generate insights/i }));
    expect(
      await screen.findByText(/improving top-10 retrieval recall/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/open paper page 2/i)).toBeInTheDocument();
  });

  it("runs research chat with verified citations, insufficient evidence, comparison, gaps, and settings", async () => {
    localStorage.setItem("researchmesh_access_token", "valid-jwt");
    let askCount = 0;

    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (url.endsWith("/auth/me")) return jsonResponse(SAMPLE_USER);
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "healthy",
          service: "ResearchMesh API",
          version: "0.1.0",
          environment: "test",
          timestamp: "2026-12-09T12:00:00Z",
          database: {
            status: "connected",
            connected: true,
            latency_ms: 1.1,
            message: "PostgreSQL connection verified.",
          },
        });
      }
      if (url.endsWith("/workspaces/ws-1")) return jsonResponse(SAMPLE_WORKSPACE);
      if (url.endsWith("/workspaces/ws-1/papers")) {
        return jsonResponse([PAPER_1, PAPER_2]);
      }
      if (url.endsWith("/workspaces/ws-1/conversations") && method === "GET") {
        return jsonResponse([]);
      }
      if (url.endsWith("/workspaces/ws-1/chat/ask") && method === "POST") {
        askCount += 1;
        if (askCount === 1) {
          return jsonResponse({
            conversation_id: "conv-1",
            message_id: "msg-1",
            answer: "Dense retrieval achieves 91% recall [S1].",
            citations: [CITATION_1],
            papers_used: [
              {
                paper_id: "paper-1",
                title: "Dense Retrieval Benchmarks",
                authors: ["Alice Researcher"],
                pages_cited: [2],
              },
            ],
            confidence: "high",
            evidence_assessment: "Grounded in 1 verified passage.",
            insufficient_evidence: false,
            created_at: "2026-12-09T12:00:00Z",
          });
        }
        return jsonResponse({
          conversation_id: "conv-1",
          message_id: "msg-2",
          answer: "Insufficient verified evidence to answer this query.",
          citations: [],
          papers_used: [],
          confidence: "low",
          evidence_assessment: "No matching chunks.",
          insufficient_evidence: true,
          created_at: "2026-12-09T12:01:00Z",
        });
      }
      if (url.endsWith("/workspaces/ws-1/research/compare") && method === "POST") {
        const sec = (summary: string, cit: typeof CITATION_1) => ({
          summary,
          citations: [cit],
          insufficient_evidence: false,
        });
        return jsonResponse({
          analysis_id: "cmp-1",
          workspace_id: "ws-1",
          papers: [
            {
              paper_id: "paper-1",
              paper_title: PAPER_1.title,
              authors: PAPER_1.authors,
              research_objectives: sec("Maximize recall", CITATION_1),
              methodologies: sec("Bi-encoder", CITATION_1),
              datasets: sec("MS MARCO", CITATION_1),
              findings: sec("91% recall", CITATION_1),
              limitations: sec("Memory overhead", CITATION_1),
            },
            {
              paper_id: "paper-2",
              paper_title: PAPER_2.title,
              authors: PAPER_2.authors,
              research_objectives: sec("Maximize precision", CITATION_2),
              methodologies: sec("Cross-encoder", CITATION_2),
              datasets: sec("BEIR", CITATION_2),
              findings: sec("+12% precision", CITATION_2),
              limitations: sec("Higher latency", CITATION_2),
            },
          ],
          similarities: [
            {
              point: "Both evaluate neural retrieval.",
              citations: [CITATION_1, CITATION_2],
            },
          ],
          differences: [
            {
              point: "Bi-encoder vs cross-encoder architecture.",
              citations: [CITATION_1, CITATION_2],
            },
          ],
          citations: [CITATION_1, CITATION_2],
          insufficient_evidence: false,
          evidence_assessment: "Grounded in both papers.",
          created_at: "2026-12-09T12:02:00Z",
        });
      }
      if (url.endsWith("/workspaces/ws-1/research/gaps") && method === "POST") {
        return jsonResponse({
          analysis_id: "gap-1",
          workspace_id: "ws-1",
          paper_ids_analyzed: ["paper-1", "paper-2"],
          collection_scope_notice:
            "Analysis is strictly scoped to the 2 uploaded paper(s) in this workspace and does not establish global novelty.",
          extracted_evidence: {
            repeatedly_studied_areas: [
              {
                kind: "extracted_evidence",
                statement: "Both papers focus on English retrieval benchmarks.",
                citations: [CITATION_1],
              },
            ],
            methodological_limitations: [],
            conflicting_findings: [],
          },
          ai_hypotheses: {
            underexplored_topics: [
              {
                kind: "ai_generated_hypothesis",
                hypothesis: "Low-resource multilingual reranking within this collection.",
                rationale: "No non-English benchmarks appear in the uploaded papers.",
                supporting_evidence_citations: [CITATION_2],
                scope_note: "Scoped only to the workspace collection.",
              },
            ],
            potential_future_directions: [],
          },
          citations: [CITATION_1, CITATION_2],
          insufficient_evidence: false,
          evidence_assessment: "Grounded across 2 papers.",
          created_at: "2026-12-09T12:03:00Z",
        });
      }
      return jsonResponse({}, 404);
    });

    const user = userEvent.setup();

    // Chat flow
    const { unmount: unmountChat } = renderAt("/workspaces/ws-1/chat");
    const input = await screen.findByLabelText(/research question/i);
    await user.type(input, "What recall does dense retrieval achieve?");
    await user.click(screen.getByRole("button", { name: /^ask$/i }));

    expect(
      await screen.findByText(/dense retrieval achieves 91% recall/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/dense bi-encoders achieved 91% top-10 recall/i),
    ).toBeInTheDocument();

    // Second question returns insufficient_evidence: true
    await user.type(
      screen.getByLabelText(/research question/i),
      "Unrelated question?",
    );
    await user.click(screen.getByRole("button", { name: /^ask$/i }));
    expect(
      await screen.findByText(/insufficient verified evidence in selected papers/i),
    ).toBeInTheDocument();
    unmountChat();

    // Compare flow
    const { unmount: unmountCompare } = renderAt("/workspaces/ws-1/compare");
    const checkboxes = await screen.findAllByRole("checkbox");
    await user.click(checkboxes[0]);
    await user.click(checkboxes[1]);
    await user.click(screen.getByRole("button", { name: /run comparison/i }));
    expect(await screen.findByText(/comparison matrix/i)).toBeInTheDocument();
    expect(screen.getByText(/verified similarities/i)).toBeInTheDocument();
    unmountCompare();

    // Gap Discovery flow
    const { unmount: unmountGaps } = renderAt("/workspaces/ws-1/gaps");
    await user.click(
      await screen.findByRole("button", { name: /discover gaps/i }),
    );
    expect(
      await screen.findByText(/1\. extracted evidence from papers/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/2\. ai-generated research hypotheses/i),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(/extracted_evidence/i).length,
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText(/ai_generated_hypothesis/i).length,
    ).toBeGreaterThanOrEqual(1);
    unmountGaps();

    // Settings & Sign Out flow
    renderAt("/settings");
    const emailMatches = await screen.findAllByText("ada@example.com");
    expect(emailMatches.length).toBeGreaterThanOrEqual(1);
    await waitFor(() => {
      expect(screen.getByText(/PostgreSQL connection verified/i)).toBeInTheDocument();
    });
    const signOutButtons = screen.getAllByRole("button", { name: /sign out/i });
    await user.click(signOutButtons[0]);
    expect(await screen.findByText(/sign in to your account/i)).toBeInTheDocument();
  });
});
