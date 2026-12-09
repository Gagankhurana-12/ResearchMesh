import { useCallback, useEffect, useState } from "react";
import { fetchHealth } from "./api/client";
import { Sidebar } from "./components/layout/Sidebar";
import { TopBar } from "./components/layout/TopBar";
import { WorkspacePanel } from "./components/workspace/WorkspacePanel";
import type { HealthResponse, WorkspaceSection } from "./types/api";

export function App() {
  const [activeSection, setActiveSection] =
    useState<WorkspaceSection>("library");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadHealth = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const result = await fetchHealth(signal);
      setHealth(result);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setHealth(null);
      setError(
        err instanceof Error ? err.message : "Failed to check backend health.",
      );
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadHealth(controller.signal);
    return () => controller.abort();
  }, [loadHealth]);

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900 lg:flex-row">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        health={health}
        loading={loading}
        error={error}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          activeSection={activeSection}
          health={health}
          loading={loading}
          onRefreshHealth={() => void loadHealth()}
        />
        <main className="flex-1">
          <WorkspacePanel
            activeSection={activeSection}
            health={health}
            loading={loading}
            error={error}
            onRetryHealth={() => void loadHealth()}
          />
        </main>
      </div>
    </div>
  );
}

export default App;
