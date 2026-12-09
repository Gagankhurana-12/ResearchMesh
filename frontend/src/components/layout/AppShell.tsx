import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowLeftRight,
  BookOpen,
  Compass,
  FileSearch,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareQuote,
  Settings,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { Link, NavLink, useNavigate, useParams } from "react-router-dom";
import { getWorkspace } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import type { WorkspaceResponse } from "../../types/api";

interface AppShellProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}

export function AppShell({ title, subtitle, actions, children }: AppShellProps) {
  const { workspaceId } = useParams<{ workspaceId: string }>();
  const { token, user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [workspace, setWorkspace] = useState<WorkspaceResponse | null>(null);

  useEffect(() => {
    if (!workspaceId || !token) {
      setWorkspace(null);
      return;
    }
    const controller = new AbortController();
    getWorkspace(token, workspaceId, controller.signal)
      .then(setWorkspace)
      .catch(() => {
        // Handled inside individual workspace views if missing/forbidden
      });
    return () => controller.abort();
  }, [workspaceId, token]);

  const workspaceNav = workspaceId
    ? [
        {
          to: `/workspaces/${workspaceId}`,
          label: "Dashboard",
          icon: LayoutDashboard,
          end: true,
        },
        {
          to: `/workspaces/${workspaceId}/library`,
          label: "Paper Library",
          icon: BookOpen,
        },
        {
          to: `/workspaces/${workspaceId}/upload`,
          label: "Upload PDF",
          icon: Upload,
        },
        {
          to: `/workspaces/${workspaceId}/chat`,
          label: "Research Assistant",
          icon: MessageSquareQuote,
        },
        {
          to: `/workspaces/${workspaceId}/citations`,
          label: "Citation Viewer",
          icon: FileSearch,
        },
        {
          to: `/workspaces/${workspaceId}/compare`,
          label: "Compare Papers",
          icon: ArrowLeftRight,
        },
        {
          to: `/workspaces/${workspaceId}/gaps`,
          label: "Research Gaps",
          icon: Compass,
        },
      ]
    : [];

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-slate-950 text-slate-100">
      <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-4">
        <Link to="/workspaces" className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <span className="block text-sm font-semibold tracking-tight text-white">
              ResearchMesh
            </span>
            <span className="block text-xs text-slate-400">
              Research Intelligence
            </span>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation menu"
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="border-b border-slate-800/80 px-4 py-3">
        <Link
          to="/workspaces"
          onClick={() => setMobileOpen(false)}
          className="flex items-center justify-between rounded-lg bg-slate-900 px-3 py-2 text-xs text-slate-200 ring-1 ring-slate-800 transition hover:bg-slate-800"
        >
          <span className="flex items-center gap-2 truncate">
            <FolderKanban className="h-3.5 w-3.5 shrink-0 text-indigo-400" />
            <span className="truncate font-medium">
              {workspace ? workspace.name : "All Workspaces"}
            </span>
          </span>
          <span className="ml-2 shrink-0 text-[11px] text-indigo-400">
            Switch
          </span>
        </Link>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {workspaceNav.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-indigo-600/20 text-white ring-1 ring-indigo-500/40"
                    : "text-slate-300 hover:bg-slate-900 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0 text-indigo-400" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}

        <div className="pt-3">
          <div className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
            Account
          </div>
          <NavLink
            to="/workspaces"
            end
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-indigo-600/20 text-white ring-1 ring-indigo-500/40"
                  : "text-slate-300 hover:bg-slate-900 hover:text-white"
              }`
            }
          >
            <FolderKanban className="h-4 w-4 shrink-0 text-slate-400" />
            <span>Workspaces</span>
          </NavLink>
          <NavLink
            to={workspaceId ? `/workspaces/${workspaceId}/settings` : "/settings"}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-indigo-600/20 text-white ring-1 ring-indigo-500/40"
                  : "text-slate-300 hover:bg-slate-900 hover:text-white"
              }`
            }
          >
            <Settings className="h-4 w-4 shrink-0 text-slate-400" />
            <span>Settings & Account</span>
          </NavLink>
        </div>
      </nav>

      <div className="border-t border-slate-800/80 p-4">
        {user && (
          <div className="mb-3 truncate">
            <div className="truncate text-sm font-medium text-white">
              {user.full_name}
            </div>
            <div className="truncate text-xs text-slate-400">{user.email}</div>
          </div>
        )}
        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="hidden w-68 shrink-0 border-r border-slate-200 lg:block">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-50 w-72 max-w-full">{sidebarContent}</div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-5 py-4 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                {title}
              </h1>
              {subtitle && (
                <p className="text-sm text-slate-500">{subtitle}</p>
              )}
            </div>
          </div>
          {actions && <div className="flex items-center gap-2.5">{actions}</div>}
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-5 lg:p-8">
          {children}
        </main>
      </div>
    </div>
  );
}
