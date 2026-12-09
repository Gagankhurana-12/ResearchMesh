import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Compass,
  FileCheck2,
  Info,
  Loader2,
  Sparkles,
} from "lucide-react";
import { useParams } from "react-router-dom";
import {
  ApiClientError,
  discoverResearchGaps,
  listPapers,
} from "../api/client";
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
  EvidenceObservation,
  GapDiscoveryResponse,
  PaperResponse,
  ResearchHypothesis,
} from "../types/api";

export function GapsPage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const { token } = useAuth();
  const { showToast } = useToast();

  const [papers, setPapers] = useState<PaperResponse[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [focus, setFocus] = useState("");
  const [loadingPapers, setLoadingPapers] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GapDiscoveryResponse | null>(null);

  const [panelCitations, setPanelCitations] = useState<CitationItem[]>([]);
  const [activeTag, setActiveTag] = useState<string | null>(null);

  const loadPapers = useCallback(async () => {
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
    void loadPapers();
  }, [loadPapers]);

  const togglePaper = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleAnalyze = async (e: FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setAnalyzing(true);
    try {
      const res = await discoverResearchGaps(token, workspaceId, {
        paper_ids: selectedIds.length > 0 ? selectedIds : null,
        focus: focus.trim() || null,
      });
      setResult(res);
      setPanelCitations(res.citations);
      setActiveTag(res.citations[0]?.source_tag ?? null);
      showToast("Research gap analysis completed.", "success");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Gap discovery failed.",
        "error",
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const renderEvidenceList = (title: string, items: EvidenceObservation[]) => (
    <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/30 p-4">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-emerald-900">
          {title}
        </h4>
        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-800">
          extracted_evidence
        </span>
      </div>
      {items.length === 0 ? (
        <p className="mt-2 text-xs text-slate-500">
          No verified observations in this category.
        </p>
      ) : (
        <ul className="mt-3 space-y-2.5">
          {items.map((item, idx) => (
            <li
              key={idx}
              className="rounded-lg border border-emerald-200/60 bg-white p-3 text-xs text-slate-800"
            >
              <p className="leading-relaxed">{item.statement}</p>
              <div className="mt-2 flex flex-wrap gap-1">
                {item.citations.map((cit) => (
                  <button
                    key={`${cit.source_tag}-${cit.chunk_id}`}
                    type="button"
                    onClick={() => {
                      setPanelCitations(item.citations);
                      setActiveTag(cit.source_tag);
                    }}
                    className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-emerald-800 ring-1 ring-emerald-200 hover:bg-emerald-100"
                  >
                    {cit.source_tag} · p.{cit.page_number}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  const renderHypothesisList = (title: string, items: ResearchHypothesis[]) => (
    <div className="rounded-xl border border-amber-200/80 bg-amber-50/30 p-4">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-900">
          {title}
        </h4>
        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-900">
          ai_generated_hypothesis
        </span>
      </div>
      {items.length === 0 ? (
        <p className="mt-2 text-xs text-slate-500">
          No hypotheses generated in this category.
        </p>
      ) : (
        <ul className="mt-3 space-y-2.5">
          {items.map((item, idx) => (
            <li
              key={idx}
              className="rounded-lg border border-amber-200/70 bg-white p-3 text-xs text-slate-800"
            >
              <p className="font-semibold text-slate-900">{item.hypothesis}</p>
              <p className="mt-1 text-slate-600">{item.rationale}</p>
              <p className="mt-1.5 text-[11px] italic text-amber-800">
                {item.scope_note}
              </p>
              {item.supporting_evidence_citations.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {item.supporting_evidence_citations.map((cit) => (
                    <button
                      key={`${cit.source_tag}-${cit.chunk_id}`}
                      type="button"
                      onClick={() => {
                        setPanelCitations(item.supporting_evidence_citations);
                        setActiveTag(cit.source_tag);
                      }}
                      className="rounded bg-amber-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-amber-900 ring-1 ring-amber-200 hover:bg-amber-100"
                    >
                      {cit.source_tag} · p.{cit.page_number}
                    </button>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  return (
    <AppShell
      title="Research Gap Discovery"
      subtitle="Analyze your uploaded collection while strictly separating paper evidence from AI-generated hypotheses."
    >
      {loadingPapers ? (
        <LoadingSkeleton rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadPapers()} />
      ) : papers.length === 0 ? (
        <EmptyState
          icon={<Compass className="h-6 w-6" />}
          title="No completed papers available"
          description="Upload and complete ingestion for at least one paper before running gap discovery."
        />
      ) : (
        <div className="space-y-6">
          <form
            onSubmit={handleAnalyze}
            className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">
                Collection Scope ({selectedIds.length || "All"}{" "}
                {selectedIds.length === 1 ? "paper" : "papers"})
              </h2>
              <span className="text-xs text-slate-500">
                Leave unchecked to analyze all {papers.length} completed papers
              </span>
            </div>

            <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {papers.map((paper) => (
                <label
                  key={paper.id}
                  className="flex cursor-pointer items-center gap-2 rounded-xl border border-slate-200 p-2.5 text-xs hover:bg-slate-50"
                >
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(paper.id)}
                    onChange={() => togglePaper(paper.id)}
                    className="rounded border-slate-300 text-indigo-600"
                  />
                  <span className="truncate font-medium text-slate-800">
                    {paper.title}
                  </span>
                </label>
              ))}
            </div>

            <div className="mt-4 flex flex-wrap gap-3">
              <input
                type="text"
                aria-label="Gap discovery focus"
                value={focus}
                onChange={(e) => setFocus(e.target.value)}
                placeholder="Optional focus (e.g., evaluation bottlenecks or conflicting claims)"
                className="min-w-64 flex-1 rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
              />
              <button
                type="submit"
                disabled={analyzing}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60"
              >
                {analyzing ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Compass className="h-4 w-4" />
                )}
                {analyzing ? "Analyzing…" : "Discover Gaps"}
              </button>
            </div>
          </form>

          {result && (
            <div className="grid gap-6 xl:grid-cols-12">
              <div className="space-y-6 xl:col-span-8">
                <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-700 shadow-2xs">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
                  <div>
                    <p className="font-semibold text-slate-900">
                      Collection Scope Notice
                    </p>
                    <p className="mt-0.5">{result.collection_scope_notice}</p>
                  </div>
                </div>

                {/* Section 1: Extracted Evidence */}
                <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
                  <div className="flex items-center gap-2">
                    <FileCheck2 className="h-5 w-5 text-emerald-600" />
                    <div>
                      <h3 className="text-base font-semibold text-slate-900">
                        1. Extracted Evidence from Papers
                      </h3>
                      <p className="text-xs text-slate-500">
                        Directly observed and verified against retrieved page
                        chunks.
                      </p>
                    </div>
                  </div>
                  {renderEvidenceList(
                    "Repeatedly Studied Areas",
                    result.extracted_evidence.repeatedly_studied_areas,
                  )}
                  {renderEvidenceList(
                    "Methodological Limitations",
                    result.extracted_evidence.methodological_limitations,
                  )}
                  {renderEvidenceList(
                    "Conflicting Findings",
                    result.extracted_evidence.conflicting_findings,
                  )}
                </section>

                {/* Section 2: AI-Generated Hypotheses */}
                <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-5 w-5 text-amber-600" />
                    <div>
                      <h3 className="text-base font-semibold text-slate-900">
                        2. AI-Generated Research Hypotheses
                      </h3>
                      <p className="text-xs text-slate-500">
                        Inferred opportunities scoped only to this uploaded
                        collection—not verified global novelty.
                      </p>
                    </div>
                  </div>
                  {renderHypothesisList(
                    "Underexplored Topics (Within Collection)",
                    result.ai_hypotheses.underexplored_topics,
                  )}
                  {renderHypothesisList(
                    "Potential Future Research Directions",
                    result.ai_hypotheses.potential_future_directions,
                  )}
                </section>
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
