import { RefreshCw } from "lucide-react";
import type { HealthResponse, WorkspaceSection } from "../../types/api";

interface TopBarProps {
  activeSection: WorkspaceSection;
  health: HealthResponse | null;
  loading: boolean;
  onRefreshHealth: () => void;
}

const SECTION_META: Record<
  WorkspaceSection,
  { title: string; subtitle: string }
> = {
  library: {
    title: "Document Library",
    subtitle: "Manage uploaded academic PDFs, metadata, and indexing status.",
  },
  chat: {
    title: "Multi-Paper Research Q&A",
    subtitle:
      "Ask cross-corpus questions grounded strictly in retrieved paper chunks.",
  },
  compare: {
    title: "Paper Comparison Matrix",
    subtitle:
      "Contrast methodology, datasets, findings, and limitations side-by-side.",
  },
  citations: {
    title: "Citations & Research Gaps",
    subtitle:
      "Inspect page-level source excerpts separately from AI-generated hypotheses.",
  },
};

export function TopBar({
  activeSection,
  health,
  loading,
  onRefreshHealth,
}: TopBarProps) {
  const meta = SECTION_META[activeSection];

  return (
    <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-slate-900">
          {meta.title}
        </h1>
        <p className="text-sm text-slate-500">{meta.subtitle}</p>
      </div>

      <div className="flex items-center gap-3">
        {health && (
          <span className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600">
            {health.environment} · v{health.version}
          </span>
        )}
        <button
          type="button"
          onClick={onRefreshHealth}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-2xs transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Check Backend
        </button>
      </div>
    </header>
  );
}
