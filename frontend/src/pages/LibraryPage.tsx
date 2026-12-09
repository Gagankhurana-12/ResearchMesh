import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import {
  ApiClientError,
  deletePaper,
  listPapers,
  retryPaperIngestion,
} from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  PaperStatusBadge,
} from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { PaperResponse, PaperStatus } from "../types/api";

export function LibraryPage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const { token } = useAuth();
  const { showToast } = useToast();

  const [papers, setPapers] = useState<PaperResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | PaperStatus>("all");

  const loadPapers = useCallback(async () => {
    if (!token || !workspaceId) return;
    setLoading(true);
    setError(null);
    try {
      setPapers(await listPapers(token, workspaceId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load papers.");
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId]);

  useEffect(() => {
    void loadPapers();
  }, [loadPapers]);

  const handleRetry = async (paper: PaperResponse) => {
    if (!token) return;
    try {
      const updated = await retryPaperIngestion(token, workspaceId, paper.id);
      setPapers((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item)),
      );
      showToast(`Re-queued "${paper.title}" for ingestion.`, "info");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Retry failed.",
        "error",
      );
    }
  };

  const handleDelete = async (paper: PaperResponse) => {
    if (!token) return;
    try {
      await deletePaper(token, workspaceId, paper.id);
      setPapers((prev) => prev.filter((item) => item.id !== paper.id));
      showToast(`Deleted "${paper.title}".`, "info");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Delete failed.",
        "error",
      );
    }
  };

  const filtered = papers.filter((paper) => {
    const matchesStatus =
      statusFilter === "all" || paper.status === statusFilter;
    const q = searchTerm.trim().toLowerCase();
    const matchesSearch =
      !q ||
      paper.title.toLowerCase().includes(q) ||
      paper.filename.toLowerCase().includes(q) ||
      (paper.authors ?? []).some((a) => a.toLowerCase().includes(q));
    return matchesStatus && matchesSearch;
  });

  return (
    <AppShell
      title="Research Paper Library"
      subtitle="Browse uploaded PDFs, verify ingestion status, and open page-level chunks."
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadPapers()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <Link
            to={`/workspaces/${workspaceId}/upload`}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <Upload className="h-3.5 w-3.5" />
            Upload PDF
          </Link>
        </div>
      }
    >
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="search"
              aria-label="Filter papers"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search title, author, filename..."
              className="w-full rounded-xl border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="status-filter" className="text-xs font-medium text-slate-600">
              Status:
            </label>
            <select
              id="status-filter"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as "all" | PaperStatus)
              }
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 outline-none focus:border-indigo-500"
            >
              <option value="all">All</option>
              <option value="completed">Completed</option>
              <option value="processing">Processing</option>
              <option value="uploaded">Queued</option>
              <option value="failed">Failed</option>
            </select>
          </div>
        </div>

        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadPapers()} />
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={<BookOpen className="h-6 w-6" />}
            title={
              papers.length === 0
                ? "Your paper library is empty"
                : "No papers match your filter"
            }
            description={
              papers.length === 0
                ? "Upload PDF research papers to extract page-indexed text and build vector embeddings."
                : "Try clearing the search query or changing the status filter."
            }
            action={
              papers.length === 0 ? (
                <Link
                  to={`/workspaces/${workspaceId}/upload`}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Upload PDF
                </Link>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Paper</th>
                    <th className="px-5 py-3">Authors</th>
                    <th className="px-5 py-3">Pages / Chunks</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map((paper) => (
                    <tr key={paper.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-4">
                        <Link
                          to={`/workspaces/${workspaceId}/papers/${paper.id}`}
                          className="font-semibold text-slate-900 hover:text-indigo-600"
                        >
                          {paper.title}
                        </Link>
                        <div className="mt-0.5 text-xs text-slate-500">
                          {paper.filename}
                        </div>
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-600">
                        {paper.authors && paper.authors.length > 0
                          ? paper.authors.join(", ")
                          : "Not specified in PDF metadata"}
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-600">
                        {paper.page_count ?? "—"} pages · {paper.chunk_count}{" "}
                        chunks
                      </td>
                      <td className="px-5 py-4">
                        <PaperStatusBadge status={paper.status} />
                      </td>
                      <td className="px-5 py-4 text-right">
                        <div className="inline-flex items-center gap-2">
                          {paper.status === "failed" && (
                            <button
                              type="button"
                              onClick={() => void handleRetry(paper)}
                              className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800 hover:bg-amber-100"
                            >
                              Retry
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => void handleDelete(paper)}
                            aria-label={`Delete ${paper.title}`}
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
