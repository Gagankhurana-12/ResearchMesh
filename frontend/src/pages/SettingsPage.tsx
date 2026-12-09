import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, Database, LogOut, RefreshCw, Save, User } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import {
  API_BASE_URL,
  ApiClientError,
  fetchHealth,
  getWorkspace,
  updateWorkspace,
} from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { HealthResponse, WorkspaceResponse } from "../types/api";

export function SettingsPage() {
  const { workspaceId } = useParams<{ workspaceId?: string }>();
  const { token, user, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [checkingHealth, setCheckingHealth] = useState(false);

  const [workspace, setWorkspace] = useState<WorkspaceResponse | null>(null);
  const [wsName, setWsName] = useState("");
  const [wsDescription, setWsDescription] = useState("");
  const [savingWs, setSavingWs] = useState(false);

  const checkSystemHealth = useCallback(async () => {
    setCheckingHealth(true);
    try {
      setHealth(await fetchHealth());
    } catch {
      setHealth(null);
    } finally {
      setCheckingHealth(false);
    }
  }, []);

  useEffect(() => {
    void checkSystemHealth();
  }, [checkSystemHealth]);

  useEffect(() => {
    if (!token || !workspaceId) {
      setWorkspace(null);
      return;
    }
    getWorkspace(token, workspaceId)
      .then((ws) => {
        setWorkspace(ws);
        setWsName(ws.name);
        setWsDescription(ws.description ?? "");
      })
      .catch(() => setWorkspace(null));
  }, [token, workspaceId]);

  const handleSaveWorkspace = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !workspace || !wsName.trim()) return;
    setSavingWs(true);
    try {
      const updated = await updateWorkspace(token, workspace.id, {
        name: wsName.trim(),
        description: wsDescription.trim() || null,
      });
      setWorkspace(updated);
      showToast("Workspace settings updated.", "success");
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to update workspace.",
        "error",
      );
    } finally {
      setSavingWs(false);
    }
  };

  const handleSignOut = () => {
    logout();
    navigate("/login");
  };

  return (
    <AppShell
      title="Settings & Account"
      subtitle="Manage your ResearchMesh account, workspace metadata, and backend connectivity."
    >
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-indigo-600" />
            <h2 className="text-base font-semibold text-slate-900">
              Account Profile
            </h2>
          </div>

          {user && (
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <dt className="text-slate-500">Full Name</dt>
                <dd className="font-medium text-slate-900">{user.full_name}</dd>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <dt className="text-slate-500">Email</dt>
                <dd className="font-medium text-slate-900">{user.email}</dd>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <dt className="text-slate-500">User ID</dt>
                <dd className="font-mono text-xs text-slate-600">{user.id}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Member Since</dt>
                <dd className="text-slate-700">
                  {new Date(user.created_at).toLocaleDateString()}
                </dd>
              </div>
            </dl>
          )}

          <button
            type="button"
            onClick={handleSignOut}
            className="mt-6 inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-indigo-600" />
              <h2 className="text-base font-semibold text-slate-900">
                API & Database Diagnostics
              </h2>
            </div>
            <button
              type="button"
              onClick={() => void checkSystemHealth()}
              disabled={checkingHealth}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw
                className={`h-3 w-3 ${checkingHealth ? "animate-spin" : ""}`}
              />
              Check
            </button>
          </div>

          <div className="mt-4 space-y-2.5 text-xs">
            <div className="rounded-lg bg-slate-50 px-3 py-2 font-mono text-slate-700">
              API Base: {API_BASE_URL}
            </div>
            {health ? (
              <div className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2.5">
                <CheckCircle2
                  className={`h-4 w-4 ${
                    health.database.connected
                      ? "text-emerald-600"
                      : "text-amber-600"
                  }`}
                />
                <span>
                  {health.service} ({health.environment}) · Database:{" "}
                  <strong>{health.database.status}</strong> —{" "}
                  {health.database.message}
                </span>
              </div>
            ) : (
              <p className="text-rose-700">
                Unable to retrieve health diagnostics from backend.
              </p>
            )}
          </div>
        </section>

        {workspace && workspace.role === "owner" && (
          <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs lg:col-span-2">
            <h2 className="text-base font-semibold text-slate-900">
              Active Workspace Settings
            </h2>
            <form onSubmit={handleSaveWorkspace} className="mt-4 space-y-4">
              <div>
                <label
                  htmlFor="settings-ws-name"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
                >
                  Workspace Name
                </label>
                <input
                  id="settings-ws-name"
                  type="text"
                  required
                  value={wsName}
                  onChange={(e) => setWsName(e.target.value)}
                  className="mt-1.5 w-full max-w-lg rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label
                  htmlFor="settings-ws-desc"
                  className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
                >
                  Description
                </label>
                <textarea
                  id="settings-ws-desc"
                  rows={2}
                  value={wsDescription}
                  onChange={(e) => setWsDescription(e.target.value)}
                  className="mt-1.5 w-full max-w-lg rounded-xl border border-slate-300 px-3.5 py-2 text-sm outline-none focus:border-indigo-500"
                />
              </div>

              <button
                type="submit"
                disabled={savingWs || !wsName.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Save className="h-3.5 w-3.5" />
                {savingWs ? "Saving…" : "Save Changes"}
              </button>
            </form>
          </section>
        )}
      </div>
    </AppShell>
  );
}
