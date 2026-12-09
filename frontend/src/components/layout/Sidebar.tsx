import {
  BookOpen,
  FileSearch,
  GitCompareArrows,
  MessageSquareQuote,
  Sparkles,
} from "lucide-react";
import type { HealthResponse, WorkspaceSection } from "../../types/api";

interface SidebarProps {
  activeSection: WorkspaceSection;
  onSelectSection: (section: WorkspaceSection) => void;
  health: HealthResponse | null;
  loading: boolean;
  error: string | null;
}

const NAV_ITEMS: Array<{
  id: WorkspaceSection;
  label: string;
  description: string;
  icon: typeof BookOpen;
}> = [
  {
    id: "library",
    label: "Document Library",
    description: "Papers & PDF ingestion",
    icon: BookOpen,
  },
  {
    id: "chat",
    label: "Research Q&A",
    description: "Grounded multi-paper chat",
    icon: MessageSquareQuote,
  },
  {
    id: "compare",
    label: "Compare Papers",
    description: "Cross-study synthesis",
    icon: GitCompareArrows,
  },
  {
    id: "citations",
    label: "Citations & Gaps",
    description: "Evidence trail & hypotheses",
    icon: FileSearch,
  },
];

export function Sidebar({
  activeSection,
  onSelectSection,
  health,
  loading,
  error,
}: SidebarProps) {
  const dbConnected = health?.database.connected ?? false;
  const apiReachable = health !== null && !error;

  return (
    <aside className="flex w-full flex-col border-b border-slate-200 bg-slate-950 text-slate-100 lg:w-72 lg:shrink-0 lg:border-r lg:border-b-0">
      <div className="flex items-center gap-3 border-b border-slate-800/80 px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
          <Sparkles className="h-5 w-5" />
        </div>
        <div>
          <span className="block text-sm font-semibold tracking-tight text-white">
            ResearchMesh
          </span>
          <span className="block text-xs text-slate-400">
            Academic Intelligence
          </span>
        </div>
      </div>

      <nav className="flex flex-1 gap-1 overflow-x-auto px-3 py-3 lg:flex-col lg:overflow-x-visible lg:py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectSection(item.id)}
              className={`flex min-w-fit items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors lg:w-full ${
                isActive
                  ? "bg-indigo-600/20 text-white ring-1 ring-indigo-500/40"
                  : "text-slate-300 hover:bg-slate-900 hover:text-white"
              }`}
            >
              <Icon
                className={`h-4 w-4 shrink-0 ${
                  isActive ? "text-indigo-400" : "text-slate-400"
                }`}
              />
              <div className="min-w-0">
                <div className="text-sm font-medium leading-tight">
                  {item.label}
                </div>
                <div className="hidden text-xs text-slate-400 lg:block">
                  {item.description}
                </div>
              </div>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-800/80 px-4 py-3.5 text-xs">
        <div className="mb-1.5 font-medium uppercase tracking-wider text-slate-400">
          System Connection
        </div>
        <div className="space-y-1.5 rounded-lg bg-slate-900/90 p-2.5 ring-1 ring-slate-800">
          <div className="flex items-center justify-between">
            <span className="text-slate-300">FastAPI Backend</span>
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                loading
                  ? "text-slate-400"
                  : apiReachable
                    ? "text-emerald-400"
                    : "text-rose-400"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  loading
                    ? "animate-pulse bg-slate-400"
                    : apiReachable
                      ? "bg-emerald-400"
                      : "bg-rose-400"
                }`}
              />
              {loading ? "Checking" : apiReachable ? "Online" : "Offline"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-300">PostgreSQL</span>
            <span
              className={`font-medium ${
                loading
                  ? "text-slate-400"
                  : dbConnected
                    ? "text-emerald-400"
                    : "text-amber-400"
              }`}
            >
              {loading
                ? "Checking"
                : health
                  ? health.database.status
                  : "Unknown"}
            </span>
          </div>
        </div>
      </div>
    </aside>
  );
}
