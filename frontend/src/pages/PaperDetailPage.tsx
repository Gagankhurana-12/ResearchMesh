import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  FileText,
  Loader2,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  ApiClientError,
  deletePaper,
  generatePaperInsights,
  getPaperDetail,
  getPaperInsights,
  getPaperStatus,
  retryPaperIngestion,
} from "../api/client";
import { CitationPanel } from "../components/citations/CitationPanel";
import { AppShell } from "../components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  PaperStatusBadge,
} from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type {
  CitationItem,
  PaperDetailResponse,
  PaperInsightResponse,
} from "../types/api";

export function PaperDetailPage() {
  const { workspaceId = "", paperId = "" } = useParams<{
    workspaceId: string;
    paperId: string;
  }>();
  const [searchParams] = useSearchParams();
  const initialPageFilter = searchParams.get("page");

  const { token } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [paper, setPaper] = useState<PaperDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [insights, setInsights] = useState<PaperInsightResponse | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [generatingInsights, setGeneratingInsights] = useState(false);

  const [pageFilter, setPageFilter] = useState<string>(initialPageFilter ?? "all");
  const [activeCitations, setActiveCitations] = useState<CitationItem[]>([]);
  const [activeTag, setActiveTag] = useState<string | null>(null);

  const loadPaper = useCallback(async () => {
    if (!token || !workspaceId || !paperId) return;
    setLoading(true);
    setError(null);
    try {
      const detail = await getPaperDetail(token, workspaceId, paperId);
      setPaper(detail);
      if (detail.status === "completed") {
        setInsightsLoading(true);
        getPaperInsights(token, workspaceId, paperId)
          .then((res) => {
            setInsights(res);
            setActiveCitations(res.citations);
          })
          .catch((err) => {
            if (!(err instanceof ApiClientError && err.status === 404)) {
              // Ignore 404 (insights simply not generated yet)
            }
          })
          .finally(() => setInsightsLoading(false));
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load paper details.",
      );
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId, paperId]);

  useEffect(() => {
    void loadPaper();
  }, [loadPaper]);

  // Poll status while paper is queued or processing
  useEffect(() => {
    if (
      !token ||
      !workspaceId ||
      !paperId ||
      !paper ||
      (paper.status !== "uploaded" && paper.status !== "processing")
    ) {
      return;
    }

    const interval = window.setInterval(() => {
      getPaperStatus(token, workspaceId, paperId)
        .then((statusRes) => {
          if (statusRes.status !== paper.status) {
            void loadPaper();
          }
        })
        .catch(() => {
          // Ignore transient polling error
        });
    }, 2500);

    return () => window.clearInterval(interval);
  }, [token, workspaceId, paperId, paper, loadPaper]);

  const handleRetry = async () => {
    if (!token || !paper) return;
    try {
      await retryPaperIngestion(token, workspaceId, paper.id);
      showToast("Re-queued paper for ingestion.", "info");
      void loadPaper();
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Retry failed.",
        "error",
      );
    }
  };

  const handleDelete = async () => {
    if (!token || !paper) return;
    try {
      await deletePaper(token, workspaceId, paper.id);
      showToast(`Deleted "${paper.title}".`, "info");
      navigate(`/workspaces/${workspaceId}/library`);
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Delete failed.",
        "error",
      );
    }
  };

  const handleGenerateInsights = async (forceRefresh = false) => {
    if (!token || !paper) return;
    setGeneratingInsights(true);
    try {
      const res = await generatePaperInsights(
        token,
        workspaceId,
        paper.id,
        forceRefresh,
      );
      setInsights(res);
      setActiveCitations(res.citations);
      showToast("Structured paper insights ready.", "success");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to generate insights.",
        "error",
      );
    } finally {
      setGeneratingInsights(false);
    }
  };

  const uniquePages = Array.from(
    new Set((paper?.chunks ?? []).map((c) => c.page_number)),
  ).sort((a, b) => a - b);

  const visibleChunks = (paper?.chunks ?? []).filter(
    (chunk) =>
      pageFilter === "all" || String(chunk.page_number) === pageFilter,
  );

  return (
    <AppShell
      title={paper ? paper.title : "Paper Details"}
      subtitle={paper ? paper.filename : "Inspect processing status, insights, and page chunks."}
      actions={
        paper && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => void loadPaper()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => void handleDelete()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-white px-3 py-2 text-xs font-medium text-rose-700 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete
            </button>
          </div>
        )
      }
    >
      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadPaper()} />
      ) : paper ? (
        <div className="space-y-6">
          {/* Metadata & Status Card */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <PaperStatusBadge status={paper.status} />
                  <span className="font-mono text-xs text-slate-400">
                    ID: {paper.id}
                  </span>
                </div>
                <h2 className="pt-1 text-lg font-semibold text-slate-900">
                  {paper.title}
                </h2>
                <p className="text-sm text-slate-600">
                  Authors:{" "}
                  {paper.authors && paper.authors.length > 0
                    ? paper.authors.join(", ")
                    : "Not present in PDF metadata"}
                </p>
              </div>

              <div className="grid grid-cols-3 gap-4 rounded-xl bg-slate-50 px-4 py-3 text-center text-xs">
                <div>
                  <div className="text-slate-500">Pages</div>
                  <div className="mt-0.5 font-semibold text-slate-900">
                    {paper.page_count ?? "—"}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Chunks</div>
                  <div className="mt-0.5 font-semibold text-slate-900">
                    {paper.chunk_count}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Size</div>
                  <div className="mt-0.5 font-semibold text-slate-900">
                    {paper.file_size_bytes
                      ? `${(paper.file_size_bytes / 1024).toFixed(0)} KB`
                      : "—"}
                  </div>
                </div>
              </div>
            </div>

            {paper.status === "failed" && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                  <span>
                    {paper.error_message || "PDF ingestion failed."}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => void handleRetry()}
                  className="rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-700"
                >
                  Retry Ingestion
                </button>
              </div>
            )}

            {(paper.status === "uploaded" || paper.status === "processing") && (
              <div className="mt-4 flex items-center gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-900">
                <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
                <span>
                  Ingestion is in progress ({paper.status}). Status updates
                  automatically.
                </span>
              </div>
            )}
          </section>

          {/* Insights + Citations */}
          {paper.status === "completed" && (
            <div className="grid gap-6 lg:grid-cols-3">
              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs lg:col-span-2">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-indigo-600" />
                    <h3 className="text-base font-semibold text-slate-900">
                      Structured Paper Insights
                    </h3>
                  </div>
                  <button
                    type="button"
                    disabled={generatingInsights}
                    onClick={() => void handleGenerateInsights(Boolean(insights))}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60"
                  >
                    {generatingInsights && (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    )}
                    {insights ? "Regenerate Insights" : "Generate Insights"}
                  </button>
                </div>

                {insightsLoading ? (
                  <LoadingSkeleton rows={3} />
                ) : !insights ? (
                  <EmptyState
                    icon={<Sparkles className="h-5 w-5" />}
                    title="No insights generated yet"
                    description="Generate a citation-backed breakdown of research problem, objectives, methodology, findings, limitations, and future work."
                  />
                ) : (
                  <div className="space-y-4">
                    {(
                      [
                        ["Research Problem", insights.research_problem],
                        ["Objectives", insights.objectives],
                        ["Methodology", insights.methodology],
                        ["Key Findings", insights.key_findings],
                        ["Limitations", insights.limitations],
                        ["Future Work", insights.future_work],
                      ] as const
                    ).map(([label, section]) => (
                      <div
                        key={label}
                        className="rounded-xl border border-slate-200 bg-slate-50/60 p-4"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                            {label}
                          </h4>
                          {section.insufficient_evidence && (
                            <span className="rounded bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
                              Insufficient Evidence
                            </span>
                          )}
                        </div>
                        <p className="mt-1.5 text-sm leading-relaxed text-slate-800">
                          {section.summary}
                        </p>
                        {section.citations.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            {section.citations.map((cit) => (
                              <button
                                key={`${cit.source_tag}-${cit.chunk_id}`}
                                type="button"
                                onClick={() => {
                                  setActiveCitations(section.citations);
                                  setActiveTag(cit.source_tag);
                                }}
                                className="rounded-md bg-indigo-50 px-2 py-0.5 font-mono text-xs font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100"
                              >
                                {cit.source_tag} · p.{cit.page_number}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <div className="lg:col-span-1">
                <CitationPanel
                  workspaceId={workspaceId}
                  citations={activeCitations}
                  activeCitationTag={activeTag}
                  onSelectTag={setActiveTag}
                />
              </div>
            </div>
          )}

          {/* Extracted Chunks Viewer */}
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-slate-500" />
                <h3 className="text-base font-semibold text-slate-900">
                  Extracted Page-Indexed Chunks
                </h3>
              </div>

              {uniquePages.length > 0 && (
                <div className="flex items-center gap-2">
                  <label
                    htmlFor="chunk-page-filter"
                    className="text-xs font-medium text-slate-600"
                  >
                    Page:
                  </label>
                  <select
                    id="chunk-page-filter"
                    value={pageFilter}
                    onChange={(e) => setPageFilter(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700"
                  >
                    <option value="all">All ({paper.chunks.length})</option>
                    {uniquePages.map((pg) => (
                      <option key={pg} value={String(pg)}>
                        Page {pg}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            {visibleChunks.length === 0 ? (
              <EmptyState
                icon={<FileText className="h-5 w-5" />}
                title="No chunks available"
                description="Chunks appear here after PDF extraction and Qdrant indexing complete."
              />
            ) : (
              <div className="space-y-3">
                {visibleChunks.map((chunk) => (
                  <div
                    key={chunk.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                      <span className="font-semibold text-slate-700">
                        Page {chunk.page_number} · Chunk #{chunk.chunk_index}
                      </span>
                      <span className="font-mono">id: {chunk.id}</span>
                    </div>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
                      {chunk.content}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      ) : null}
    </AppShell>
  );
}
