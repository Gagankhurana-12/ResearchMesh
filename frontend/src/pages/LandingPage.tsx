import { useEffect, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Compass,
  FileCheck2,
  GitCompareArrows,
  MessageSquareQuote,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import { fetchHealth } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { HealthResponse } from "../types/api";

const CAPABILITIES = [
  {
    title: "Page-Provenance PDF Ingestion",
    description:
      "Extract text with PyMuPDF and track every chunk by paper ID, page number, and stable chunk ID.",
    icon: FileCheck2,
  },
  {
    title: "Verified Multi-Paper Q&A",
    description:
      "Ask questions across uploaded papers and inspect page-level citations verified before rendering.",
    icon: MessageSquareQuote,
  },
  {
    title: "Structured Paper Comparison",
    description:
      "Contrast objectives, methodologies, datasets, findings, and limitations side-by-side.",
    icon: GitCompareArrows,
  },
  {
    title: "Honest Gap Discovery",
    description:
      "Separate evidence extracted from your corpus from AI-generated hypotheses—never claiming global novelty.",
    icon: Compass,
  },
];

export function LandingPage() {
  const { isAuthenticated } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then(setHealth)
      .catch(() => setHealth(null));
    return () => controller.abort();
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Sparkles className="h-5 w-5" />
            </div>
            <span className="text-base font-semibold tracking-tight text-slate-900">
              ResearchMesh
            </span>
          </Link>

          <nav className="flex items-center gap-3">
            {isAuthenticated ? (
              <Link
                to="/workspaces"
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
              >
                Open Workspaces
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-lg px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
                >
                  Create Account
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-16">
        <section className="max-w-3xl">
          <div className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            <BookOpen className="h-3.5 w-3.5" />
            Evidence-Grounded Academic Intelligence
          </div>

          <h1 className="mt-5 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
            Interrogate your research library with verifiable page citations.
          </h1>

          <p className="mt-4 text-lg leading-relaxed text-slate-600">
            Upload academic PDFs into isolated workspaces, query across multiple
            papers, compare methodologies, and uncover research gaps—without
            fabricated citations or ungrounded claims.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Link
              to={isAuthenticated ? "/workspaces" : "/register"}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
            >
              {isAuthenticated ? "Go to Workspaces" : "Get Started Free"}
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/login"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
            >
              Sign In
            </Link>
          </div>

          {health && (
            <div className="mt-6 inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600">
              <span
                className={`h-2 w-2 rounded-full ${
                  health.database.connected ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              <span>
                API Online ({health.version}) · Database: {health.database.status}
              </span>
            </div>
          )}
        </section>

        <section className="mt-16 grid gap-6 sm:grid-cols-2">
          {CAPABILITIES.map((cap) => {
            const Icon = cap.icon;
            return (
              <div
                key={cap.title}
                className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs"
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                  <Icon className="h-5 w-5" />
                </div>
                <h2 className="mt-4 text-base font-semibold text-slate-900">
                  {cap.title}
                </h2>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                  {cap.description}
                </p>
              </div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
