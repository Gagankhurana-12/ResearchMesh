import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeftRight,
  BookOpen,
  Compass,
  MessageSquareQuote,
  Upload,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import {
  getWorkspace,
  listConversations,
  listPapers,
} from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  PaperStatusBadge,
} from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import type {
  ConversationSummaryResponse,
  PaperResponse,
  WorkspaceResponse,
} from "../types/api";

export function WorkspaceDashboardPage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const { token } = useAuth();

  const [workspace, setWorkspace] = useState<WorkspaceResponse | null>(null);
  const [papers, setPapers] = useState<PaperResponse[]>([]);
  const [conversations, setConversations] = useState<
    ConversationSummaryResponse[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    if (!token || !workspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const [ws, paperList, convList] = await Promise.all([
        getWorkspace(token, workspaceId),
        listPapers(token, workspaceId),
        listConversations(token, workspaceId),
      ]);
      setWorkspace(ws);
      setPapers(paperList);
      setConversations(convList);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load workspace data.",
      );
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const completedCount = papers.filter((p) => p.status === "completed").length;
  const activeCount = papers.filter(
    (p) => p.status === "uploaded" || p.status === "processing",
  ).length;
  const failedCount = papers.filter((p) => p.status === "failed").length;

  return (
    <AppShell
      title={workspace ? workspace.name : "Workspace Dashboard"}
      subtitle={
        workspace?.description ||
        "Monitor indexed papers, recent Q&A sessions, and launch research workflows."
      }
      actions={
        <Link
          to={`/workspaces/${workspaceId}/upload`}
          className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700"
        >
          <Upload className="h-3.5 w-3.5" />
          Upload PDF
        </Link>
      }
    >
      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadDashboard()} />
      ) : (
        <div className="space-y-8">
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="text-xs font-medium text-slate-500">
                Total Papers
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {papers.length}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="text-xs font-medium text-slate-500">
                Indexed & Ready
              </div>
              <div className="mt-2 text-2xl font-bold text-emerald-700">
                {completedCount}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="text-xs font-medium text-slate-500">
                Processing / Failed
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900">
                {activeCount}{" "}
                <span className="text-sm font-normal text-slate-400">/</span>{" "}
                <span className="text-rose-600">{failedCount}</span>
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="text-xs font-medium text-slate-500">
                Conversations
              </div>
              <div className="mt-2 text-2xl font-bold text-indigo-700">
                {conversations.length}
              </div>
            </div>
          </section>

          <section className="grid gap-4 sm:grid-cols-3">
            <Link
              to={`/workspaces/${workspaceId}/chat`}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs transition hover:border-indigo-300"
            >
              <MessageSquareQuote className="h-5 w-5 text-indigo-600" />
              <h2 className="mt-3 text-sm font-semibold text-slate-900">
                Ask Research Assistant
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Query across your indexed papers with verified page citations.
              </p>
            </Link>
            <Link
              to={`/workspaces/${workspaceId}/compare`}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs transition hover:border-indigo-300"
            >
              <ArrowLeftRight className="h-5 w-5 text-indigo-600" />
              <h2 className="mt-3 text-sm font-semibold text-slate-900">
                Compare Papers
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Contrast methodologies, datasets, findings, and limitations.
              </p>
            </Link>
            <Link
              to={`/workspaces/${workspaceId}/gaps`}
              className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs transition hover:border-indigo-300"
            >
              <Compass className="h-5 w-5 text-indigo-600" />
              <h2 className="mt-3 text-sm font-semibold text-slate-900">
                Discover Research Gaps
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Inspect extracted evidence vs AI-generated gap hypotheses.
              </p>
            </Link>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Recent Papers
                </h2>
                <Link
                  to={`/workspaces/${workspaceId}/library`}
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                >
                  View All
                </Link>
              </div>
              {papers.length === 0 ? (
                <EmptyState
                  icon={<BookOpen className="h-5 w-5" />}
                  title="No papers uploaded"
                  description="Upload a PDF research paper to start indexing."
                  action={
                    <Link
                      to={`/workspaces/${workspaceId}/upload`}
                      className="rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                    >
                      Upload PDF
                    </Link>
                  }
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {papers.slice(0, 5).map((paper) => (
                    <li
                      key={paper.id}
                      className="flex items-center justify-between gap-3 py-3"
                    >
                      <div className="min-w-0">
                        <Link
                          to={`/workspaces/${workspaceId}/papers/${paper.id}`}
                          className="block truncate text-sm font-medium text-slate-900 hover:text-indigo-600"
                        >
                          {paper.title}
                        </Link>
                        <div className="text-xs text-slate-500">
                          {paper.page_count ?? "—"} pages · {paper.chunk_count}{" "}
                          chunks
                        </div>
                      </div>
                      <PaperStatusBadge status={paper.status} />
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">
                  Recent Conversations
                </h2>
                <Link
                  to={`/workspaces/${workspaceId}/chat`}
                  className="text-xs font-semibold text-indigo-600 hover:text-indigo-700"
                >
                  Open Chat
                </Link>
              </div>
              {conversations.length === 0 ? (
                <EmptyState
                  icon={<MessageSquareQuote className="h-5 w-5" />}
                  title="No conversations yet"
                  description="Ask a grounded question across your workspace papers."
                />
              ) : (
                <ul className="divide-y divide-slate-100">
                  {conversations.slice(0, 5).map((conv) => (
                    <li key={conv.id} className="py-3">
                      <Link
                        to={`/workspaces/${workspaceId}/chat?conversation=${conv.id}`}
                        className="block truncate text-sm font-medium text-slate-900 hover:text-indigo-600"
                      >
                        {conv.title}
                      </Link>
                      <div className="text-xs text-slate-500">
                        Updated {new Date(conv.updated_at).toLocaleString()}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
        </div>
      )}
    </AppShell>
  );
}
