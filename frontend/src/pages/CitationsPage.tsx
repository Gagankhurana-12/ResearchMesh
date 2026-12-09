import { useCallback, useEffect, useState } from "react";
import { FileSearch } from "lucide-react";
import { useParams } from "react-router-dom";
import {
  getConversationDetail,
  listConversations,
  listPapers,
} from "../api/client";
import { CitationPanel } from "../components/citations/CitationPanel";
import { AppShell } from "../components/layout/AppShell";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/ui/Feedback";
import { useAuth } from "../context/AuthContext";
import type { CitationItem, PaperResponse } from "../types/api";

export function CitationsPage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const { token } = useAuth();

  const [citations, setCitations] = useState<CitationItem[]>([]);
  const [papers, setPapers] = useState<PaperResponse[]>([]);
  const [selectedPaperId, setSelectedPaperId] = useState<string>("all");
  const [activeTag, setActiveTag] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCitations = useCallback(async () => {
    if (!token || !workspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const [paperList, convSummaries] = await Promise.all([
        listPapers(token, workspaceId),
        listConversations(token, workspaceId),
      ]);
      setPapers(paperList);

      const details = await Promise.all(
        convSummaries
          .slice(0, 10)
          .map((c) => getConversationDetail(token, workspaceId, c.id)),
      );

      const collected: CitationItem[] = [];
      const seen = new Set<string>();
      for (const conv of details) {
        for (const msg of conv.messages) {
          for (const cit of msg.citations ?? []) {
            const key = `${cit.chunk_id}-${cit.source_tag}`;
            if (!seen.has(key)) {
              seen.add(key);
              collected.push(cit);
            }
          }
        }
      }
      setCitations(collected);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load citations.",
      );
    } finally {
      setLoading(false);
    }
  }, [token, workspaceId]);

  useEffect(() => {
    void loadCitations();
  }, [loadCitations]);

  const filtered = citations.filter(
    (c) => selectedPaperId === "all" || c.paper_id === selectedPaperId,
  );

  return (
    <AppShell
      title="Citation Viewer"
      subtitle="Audit verified page-level citations and supporting excerpts collected from your workspace research chats."
    >
      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadCitations()} />
      ) : citations.length === 0 ? (
        <EmptyState
          icon={<FileSearch className="h-6 w-6" />}
          title="No citations recorded yet"
          description="Ask questions in Research Assistant to generate verified citations linking claims to exact paper pages."
        />
      ) : (
        <div className="space-y-4">
          <div className="flex items-center gap-2">
            <label
              htmlFor="citation-paper-filter"
              className="text-xs font-medium text-slate-600"
            >
              Filter by Paper:
            </label>
            <select
              id="citation-paper-filter"
              value={selectedPaperId}
              onChange={(e) => setSelectedPaperId(e.target.value)}
              className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
            >
              <option value="all">All Papers ({citations.length})</option>
              {papers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          </div>

          <CitationPanel
            workspaceId={workspaceId}
            citations={filtered}
            activeCitationTag={activeTag}
            onSelectTag={setActiveTag}
            title="Verified Workspace Citations"
          />
        </div>
      )}
    </AppShell>
  );
}
