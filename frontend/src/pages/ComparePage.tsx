import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowLeftRight, Loader2 } from "lucide-react";
import { useParams } from "react-router-dom";
import { ApiClientError, comparePapers, listPapers } from "../api/client";
import { CitationPanel } from "../components/citations/CitationPanel";
import { AppShell } from "../components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type {
  CitationItem,
  PaperComparisonResponse,
  PaperResponse,
} from "../types/api";

export function ComparePage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const { token } = useAuth();
  const { showToast } = useToast();

  const [papers, setPapers] = useState<PaperResponse[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [focus, setFocus] = useState("");
  const [loadingPapers, setLoadingPapers] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PaperComparisonResponse | null>(null);

  const [panelCitations, setPanelCitations] = useState<CitationItem[]>([]);
  const [activeTag, setActiveTag] = useState<string | null>(null);

  const loadCompletedPapers = useCallback(async () => {
    if (!token || !workspaceId) return;
    setLoadingPapers(true);
    setError(null);
    try {
      const list = await listPapers(token, workspaceId);
      setPapers(list.filter((p) => p.status === "completed"));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load papers.",
      );
    } finally {
      setLoadingPapers(false);
    }
  }, [token, workspaceId]);

  useEffect(() => {
    void loadCompletedPapers();
  }, [loadCompletedPapers]);

  const togglePaper = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleCompare = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || selectedIds.length < 2) return;
    setComparing(true);
    try {
      const res = await comparePapers(token, workspaceId, {
        paper_ids: selectedIds,
        focus: focus.trim() || null,
      });
      setResult(res);
      setPanelCitations(res.citations);
      setActiveTag(res.citations[0]?.source_tag ?? null);
      showToast("Paper comparison completed.", "success");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Comparison failed.",
        "error",
      );
    } finally {
      setComparing(false);
    }
  };

  const inspectCitations = (citations: CitationItem[]) => {
    setPanelCitations(citations);
    setActiveTag(citations[0]?.source_tag ?? null);
  };

  return (
    <AppShell
      title="Compare Papers"
      subtitle="Select two or more completed papers to compare objectives, methods, datasets, findings, and limitations."
    >
      {loadingPapers ? (
        <LoadingSkeleton rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadCompletedPapers()} />
      ) : papers.length < 2 ? (
        <EmptyState
          icon={<ArrowLeftRight className="h-6 w-6" />}
          title="At least two completed papers are required"
          description="Upload and complete ingestion for at least two PDF papers in this workspace to run a cited comparison."
        />
      ) : (
        <div className="space-y-6">
          <form
            onSubmit={handleCompare}
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">
                Select Papers to Compare ({selectedIds.length} selected)
              </h2>
              <span className="text-xs text-slate-500">Minimum 2 papers</span>
            </div>

            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {papers.map((paper) => (
                <label
                  key={paper.id}
                  className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-sm transition ${
                    selectedIds.includes(paper.id)
                      ? "border-indigo-400 bg-indigo-50/50"
                      : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(paper.id)}
                    onChange={() => togglePaper(paper.id)}
                    className="mt-1 rounded border-slate-300 text-indigo-600"
                  />
                  <div className="min-w-0">
                    <div className="truncate font-medium text-slate-900">
                      {paper.title}
                    </div>
                    <div className="text-xs text-slate-500">
                      {paper.page_count ?? "—"} pages
                    </div>
                  </div>
                </label>
              ))}
            </div>

            <div className="mt-4 flex flex-wrap gap-3">
              <input
                type="text"
                aria-label="Comparison focus"
                value={focus}
                onChange={(e) => setFocus(e.target.value)}
                placeholder="Optional focus (e.g., evaluation datasets and latency trade-offs)"
                className="min-w-64 flex-1 rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
              />
              <button
                type="submit"
                disabled={comparing || selectedIds.length < 2}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {comparing ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <ArrowLeftRight className="h-4 w-4" />
                )}
                {comparing ? "Comparing…" : "Run Comparison"}
              </button>
            </div>
          </form>

          {result && (
            <div className="grid gap-6 xl:grid-cols-12">
              <div className="space-y-6 xl:col-span-8">
                {/* Matrix */}
                <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
                  <div className="border-b border-slate-200 px-5 py-3.5">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Comparison Matrix
                    </h3>
                    <p className="text-xs text-slate-500">
                      {result.evidence_assessment}
                    </p>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                        <tr>
                          <th className="px-4 py-3">Dimension</th>
                          {result.papers.map((p) => (
                            <th key={p.paper_id} className="px-4 py-3">
                              {p.paper_title}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(
                          [
                            ["Objectives", "research_objectives"],
                            ["Methodologies", "methodologies"],
                            ["Datasets", "datasets"],
                            ["Findings", "findings"],
                            ["Limitations", "limitations"],
                          ] as const
                        ).map(([label, key]) => (
                          <tr key={key} className="align-top">
                            <td className="px-4 py-3 font-semibold text-slate-800">
                              {label}
                            </td>
                            {result.papers.map((entry) => {
                              const sec = entry[key];
                              return (
                                <td key={entry.paper_id} className="px-4 py-3">
                                  <p className="leading-relaxed text-slate-700">
                                    {sec.summary}
                                  </p>
                                  {sec.citations.length > 0 && (
                                    <div className="mt-2 flex flex-wrap gap-1">
                                      {sec.citations.map((cit) => (
                                        <button
                                          key={`${cit.source_tag}-${cit.chunk_id}`}
                                          type="button"
                                          onClick={() =>
                                            inspectCitations(sec.citations)
                                          }
                                          className="rounded bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100"
                                        >
                                          {cit.source_tag} · p.{cit.page_number}
                                        </button>
                                      ))}
                                    </div>
                                  )}
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>

                {/* Similarities & Differences */}
                <div className="grid gap-4 sm:grid-cols-2">
                  <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Verified Similarities
                    </h3>
                    {result.similarities.length === 0 ? (
                      <p className="mt-2 text-xs text-slate-500">
                        No cited similarities identified.
                      </p>
                    ) : (
                      <ul className="mt-3 space-y-3">
                        {result.similarities.map((item, idx) => (
                          <li
                            key={idx}
                            className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs text-slate-700"
                          >
                            <p>{item.point}</p>
                            <div className="mt-2 flex flex-wrap gap-1">
                              {item.citations.map((c) => (
                                <button
                                  key={`${c.source_tag}-${c.chunk_id}`}
                                  type="button"
                                  onClick={() =>
                                    inspectCitations(item.citations)
                                  }
                                  className="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] text-indigo-700 ring-1 ring-indigo-200"
                                >
                                  {c.source_tag} · p.{c.page_number}
                                </button>
                              ))}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                    <h3 className="text-sm font-semibold text-slate-900">
                      Verified Differences
                    </h3>
                    {result.differences.length === 0 ? (
                      <p className="mt-2 text-xs text-slate-500">
                        No cited differences identified.
                      </p>
                    ) : (
                      <ul className="mt-3 space-y-3">
                        {result.differences.map((item, idx) => (
                          <li
                            key={idx}
                            className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs text-slate-700"
                          >
                            <p>{item.point}</p>
                            <div className="mt-2 flex flex-wrap gap-1">
                              {item.citations.map((c) => (
                                <button
                                  key={`${c.source_tag}-${c.chunk_id}`}
                                  type="button"
                                  onClick={() =>
                                    inspectCitations(item.citations)
                                  }
                                  className="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] text-indigo-700 ring-1 ring-indigo-200"
                                >
                                  {c.source_tag} · p.{c.page_number}
                                </button>
                              ))}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                </div>
              </div>

              <div className="xl:col-span-4">
                <CitationPanel
                  workspaceId={workspaceId}
                  citations={panelCitations}
                  activeCitationTag={activeTag}
                  onSelectTag={setActiveTag}
                />
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
