import { BookOpen, ExternalLink, FileText, X } from "lucide-react";
import { Link } from "react-router-dom";
import type { CitationItem } from "../../types/api";

interface CitationPanelProps {
  workspaceId: string;
  citations: CitationItem[];
  activeCitationTag?: string | null;
  onSelectTag?: (tag: string) => void;
  onClose?: () => void;
  title?: string;
}

export function CitationPanel({
  workspaceId,
  citations,
  activeCitationTag,
  onSelectTag,
  onClose,
  title = "Verified Source Citations",
}: CitationPanelProps) {
  return (
    <aside
      aria-label="Citation viewer"
      className="flex h-full flex-col rounded-2xl border border-slate-200 bg-white shadow-2xs"
    >
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-indigo-600" />
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
            {citations.length}
          </span>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close citation viewer"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {citations.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 text-center">
            <FileText className="mx-auto h-6 w-6 text-slate-400" />
            <p className="mt-2 text-xs font-medium text-slate-700">
              No citations selected
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Click any citation badge in an answer, comparison, or gap item to
              inspect its source paper and page excerpt.
            </p>
          </div>
        ) : (
          citations.map((citation) => {
            const isHighlighted = activeCitationTag === citation.source_tag;
            return (
              <div
                key={`${citation.source_tag}-${citation.chunk_id}`}
                onClick={() => onSelectTag?.(citation.source_tag)}
                className={`rounded-xl border p-3.5 transition ${
                  isHighlighted
                    ? "border-indigo-400 bg-indigo-50/40 ring-1 ring-indigo-300"
                    : "border-slate-200 bg-slate-50/60 hover:border-slate-300"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-indigo-600 px-1.5 py-0.5 font-mono text-xs font-semibold text-white">
                      {citation.source_tag}
                    </span>
                    <span className="rounded bg-white px-2 py-0.5 text-xs font-medium text-slate-700 ring-1 ring-slate-200">
                      Page {citation.page_number}
                    </span>
                  </div>
                  <span className="font-mono text-[11px] text-slate-500">
                    score {citation.similarity_score.toFixed(2)}
                  </span>
                </div>

                <h3 className="mt-2 text-sm font-semibold text-slate-900">
                  {citation.paper_title}
                </h3>

                <blockquote className="mt-2 rounded-lg border-l-2 border-indigo-400 bg-white px-3 py-2 text-xs leading-relaxed text-slate-700">
                  “{citation.supporting_excerpt}”
                </blockquote>

                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                  <span className="font-mono">
                    chunk: {citation.chunk_id.slice(0, 8)}…
                  </span>
                  <Link
                    to={`/workspaces/${workspaceId}/papers/${citation.paper_id}?page=${citation.page_number}`}
                    className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-700"
                  >
                    Open Paper Page {citation.page_number}
                    <ExternalLink className="h-3 w-3" />
                  </Link>
                </div>
              </div>
            );
          })
        )}
      </div>
    </aside>
  );
}
