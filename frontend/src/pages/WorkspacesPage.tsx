import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowRight, FolderKanban, Loader2, Plus, Trash2 } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import {
  ApiClientError,
  createWorkspace,
  deleteWorkspace,
  listWorkspaces,
} from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { WorkspaceResponse } from "../types/api";

export function WorkspacesPage() {
  const { token } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [workspaces, setWorkspaces] = useState<WorkspaceResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  const loadWorkspaces = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const data = await listWorkspaces(token);
      setWorkspaces(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load workspaces.",
      );
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadWorkspaces();
  }, [loadWorkspaces]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !name.trim()) return;
    setCreating(true);
    try {
      const created = await createWorkspace(token, {
        name: name.trim(),
        description: description.trim() || null,
      });
      setName("");
      setDescription("");
      setWorkspaces((prev) => [created, ...prev]);
      showToast(`Workspace "${created.name}" created.`, "success");
      navigate(`/workspaces/${created.id}`);
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to create workspace.",
        "error",
      );
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (ws: WorkspaceResponse) => {
    if (!token) return;
    try {
      await deleteWorkspace(token, ws.id);
      setWorkspaces((prev) => prev.filter((item) => item.id !== ws.id));
      showToast(`Deleted workspace "${ws.name}".`, "info");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Could not delete workspace.",
        "error",
      );
    }
  };

  return (
    <AppShell
      title="Workspaces"
      subtitle="Create or select an isolated research workspace for your papers and conversations."
    >
      <div className="grid gap-8 lg:grid-cols-3">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs lg:col-span-1">
          <h2 className="text-base font-semibold text-slate-900">
            New Research Workspace
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Papers, embeddings, and Q&A histories stay isolated inside each
            workspace.
          </p>

          <form onSubmit={handleCreate} className="mt-5 space-y-4">
            <div>
              <label
                htmlFor="ws-name"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
              >
                Workspace Name
              </label>
              <input
                id="ws-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Retrieval-Augmented Generation"
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <div>
              <label
                htmlFor="ws-description"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
              >
                Description (Optional)
              </label>
              <textarea
                id="ws-description"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Scope or research question for this collection"
                className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <button
              type="submit"
              disabled={creating || !name.trim()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {creating ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Plus className="h-4 w-4" />
              )}
              Create Workspace
            </button>
          </form>
        </section>

        <section className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Your Workspaces
            </h2>
            <span className="text-xs text-slate-500">
              {workspaces.length} total
            </span>
          </div>

          {loading ? (
            <LoadingSkeleton rows={3} />
          ) : error ? (
            <ErrorState message={error} onRetry={() => void loadWorkspaces()} />
          ) : workspaces.length === 0 ? (
            <EmptyState
              icon={<FolderKanban className="h-6 w-6" />}
              title="No workspaces yet"
              description="Create your first workspace on the left to start uploading academic PDFs."
            />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {workspaces.map((ws) => (
                <div
                  key={ws.id}
                  className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs transition hover:border-indigo-300"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-base font-semibold text-slate-900">
                        {ws.name}
                      </h3>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                        {ws.role ?? "member"}
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm text-slate-500">
                      {ws.description || "No description provided."}
                    </p>
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-3">
                    <Link
                      to={`/workspaces/${ws.id}`}
                      className="inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-600 hover:text-indigo-700"
                    >
                      Open Workspace
                      <ArrowRight className="h-4 w-4" />
                    </Link>

                    {ws.role === "owner" && (
                      <button
                        type="button"
                        onClick={() => void handleDelete(ws)}
                        aria-label={`Delete workspace ${ws.name}`}
                        className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
