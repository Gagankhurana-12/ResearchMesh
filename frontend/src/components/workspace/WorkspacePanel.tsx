import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Database,
  FileSearch,
  GitCompareArrows,
  Loader2,
  MessageSquareQuote,
} from "lucide-react";
import { API_BASE_URL } from "../../api/client";
import type { HealthResponse, WorkspaceSection } from "../../types/api";

interface WorkspacePanelProps {
  activeSection: WorkspaceSection;
  health: HealthResponse | null;
  loading: boolean;
  error: string | null;
  onRetryHealth: () => void;
}

const WORKSPACE_DETAILS: Record<
  WorkspaceSection,
  {
    badge: string;
    heading: string;
    description: string;
    icon: typeof BookOpen;
    plannedCapabilities: string[];
  }
> = {
  library: {
    badge: "Workspace Ready",
    heading: "No research papers ingested yet",
    description:
      "Your document library connects directly to PostgreSQL metadata storage and PyMuPDF chunk extraction. Upload endpoints will appear here in the next milestone.",
    icon: BookOpen,
    plannedCapabilities: [
      "Upload multiple academic PDFs with validation",
      "Preserve paper ID, page number, and chunk ID per segment",
      "Track real extraction & Qdrant indexing status",
    ],
  },
  chat: {
    badge: "Evidence-Grounded Q&A",
    heading: "Start a grounded research session",
    description:
      "Questions will retrieve matching chunks from Qdrant using OpenAI embeddings and synthesize cited answers via the modular Groq LLM provider.",
    icon: MessageSquareQuote,
    plannedCapabilities: [
      "Retrieve top-k verified paper chunks before generation",
      "Explicitly report when evidence is insufficient",
      "Attach clickable page-level citations to every claim",
    ],
  },
  compare: {
    badge: "Cross-Study Analysis",
    heading: "Select papers to compare",
    description:
      "Compare methodologies, datasets, experimental setups, and reported limitations across multiple uploaded papers.",
    icon: GitCompareArrows,
    plannedCapabilities: [
      "Side-by-side structured evidence extraction",
      "Highlight agreements and contradictions with citations",
      "Separate verified paper facts from synthesized takeaways",
    ],
  },
  citations: {
    badge: "Verification & Discovery",
    heading: "Citation inspector & gap analysis",
    description:
      "Inspect raw extracted passages alongside AI-generated research gap hypotheses—always clearly labeled as distinct.",
    icon: FileSearch,
    plannedCapabilities: [
      "Inspect exact source text, paper ID, and page number",
      "Surface open research questions across your corpus",
      "Maintain strict separation between evidence and hypotheses",
    ],
  },
};

export function WorkspacePanel({
  activeSection,
  health,
  loading,
  error,
  onRetryHealth,
}: WorkspacePanelProps) {
  const view = WORKSPACE_DETAILS[activeSection];
  const Icon = view.icon;

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 p-6">
      {loading && !health && (
        <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600 shadow-2xs">
          <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
          <span>Connecting to backend API at {API_BASE_URL}...</span>
        </div>
      )}

      {error && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <div>
              <p className="font-medium">Backend API unreachable</p>
              <p className="text-xs text-rose-700">
                {error} (Target: <code className="font-mono">{API_BASE_URL}/health</code>)
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onRetryHealth}
            className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 transition hover:bg-rose-100"
          >
            Retry Connection
          </button>
        </div>
      )}

      {health && !error && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${
            health.database.connected
              ? "border-emerald-200 bg-emerald-50/70 text-emerald-900"
              : "border-amber-200 bg-amber-50/80 text-amber-900"
          }`}
        >
          <div className="flex items-center gap-2.5">
            {health.database.connected ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            ) : (
              <Database className="h-4 w-4 shrink-0 text-amber-600" />
            )}
            <div>
              <span className="font-medium">{health.service}</span>
              <span className="mx-2 text-slate-400">·</span>
              <span>{health.database.message}</span>
              {health.database.latency_ms !== null && (
                <span className="ml-2 text-xs text-slate-600">
                  ({health.database.latency_ms} ms)
                </span>
              )}
            </div>
          </div>
          <span className="rounded-md bg-white/80 px-2.5 py-1 font-mono text-xs ring-1 ring-black/5">
            status: {health.status}
          </span>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-2xs lg:col-span-2">
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            <Icon className="h-3.5 w-3.5" />
            {view.badge}
          </div>

          <h2 className="mt-4 text-xl font-semibold tracking-tight text-slate-900">
            {view.heading}
          </h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-600">
            {view.description}
          </p>

          <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-5">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Module Pipeline
            </div>
            <ul className="mt-3 space-y-2.5">
              {view.plannedCapabilities.map((item) => (
                <li
                  key={item}
                  className="flex items-start gap-2.5 text-sm text-slate-700"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <aside className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
          <h3 className="text-sm font-semibold text-slate-900">
            Citation & Evidence Panel
          </h3>
          <p className="mt-2 text-xs leading-relaxed text-slate-500">
            When queries run, verified source excerpts (paper ID, page number,
            and chunk ID) will be pinned here separately from AI hypotheses.
          </p>

          <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4 text-center">
            <FileSearch className="mx-auto h-6 w-6 text-slate-400" />
            <p className="mt-2 text-xs font-medium text-slate-700">
              No active citations
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Run a grounded query once papers are indexed to inspect source
              chunks.
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}
