import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Loader2,
  MessageSquarePlus,
  MessageSquareQuote,
  Send,
  Trash2,
} from "lucide-react";
import { useParams, useSearchParams } from "react-router-dom";
import {
  ApiClientError,
  askResearchQuestion,
  deleteConversation,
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
import { useToast } from "../context/ToastContext";
import type {
  CitationItem,
  ConversationSummaryResponse,
  MessageResponse,
  PaperResponse,
} from "../types/api";

export function ChatPage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const { token } = useAuth();
  const { showToast } = useToast();

  const [papers, setPapers] = useState<PaperResponse[]>([]);
  const [selectedPaperIds, setSelectedPaperIds] = useState<string[]>([]);
  const [conversations, setConversations] = useState<
    ConversationSummaryResponse[]
  >([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(
    searchParams.get("conversation"),
  );
  const [messages, setMessages] = useState<MessageResponse[]>([]);

  const [loadingInit, setLoadingInit] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [panelCitations, setPanelCitations] = useState<CitationItem[]>([]);
  const [activeCitationTag, setActiveCitationTag] = useState<string | null>(
    null,
  );

  const loadWorkspaceChatData = useCallback(async () => {
    if (!token || !workspaceId) return;
    setLoadingInit(true);
    setError(null);
    try {
      const [paperList, convList] = await Promise.all([
        listPapers(token, workspaceId),
        listConversations(token, workspaceId),
      ]);
      setPapers(paperList.filter((p) => p.status === "completed"));
      setConversations(convList);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load chat workspace.",
      );
    } finally {
      setLoadingInit(false);
    }
  }, [token, workspaceId]);

  useEffect(() => {
    void loadWorkspaceChatData();
  }, [loadWorkspaceChatData]);

  const loadConversation = useCallback(
    async (convId: string) => {
      if (!token || !workspaceId) return;
      setLoadingMessages(true);
      try {
        const detail = await getConversationDetail(token, workspaceId, convId);
        setMessages(detail.messages);
        const lastAssistant = [...detail.messages]
          .reverse()
          .find((m) => m.role === "assistant" && (m.citations?.length ?? 0) > 0);
        setPanelCitations(lastAssistant?.citations ?? []);
      } catch (err) {
        showToast(
          err instanceof Error ? err.message : "Could not load conversation.",
          "error",
        );
      } finally {
        setLoadingMessages(false);
      }
    },
    [token, workspaceId, showToast],
  );

  useEffect(() => {
    if (activeConvId) {
      void loadConversation(activeConvId);
    } else {
      setMessages([]);
      setPanelCitations([]);
    }
  }, [activeConvId, loadConversation]);

  const togglePaperSelection = (paperId: string) => {
    setSelectedPaperIds((prev) =>
      prev.includes(paperId)
        ? prev.filter((id) => id !== paperId)
        : [...prev, paperId],
    );
  };

  const handleNewConversation = () => {
    setActiveConvId(null);
    setSearchParams({});
    setMessages([]);
    setPanelCitations([]);
    setActiveCitationTag(null);
  };

  const handleDeleteConversation = async (convId: string) => {
    if (!token) return;
    try {
      await deleteConversation(token, workspaceId, convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConvId === convId) {
        handleNewConversation();
      }
      showToast("Conversation deleted.", "info");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Failed to delete conversation.",
        "error",
      );
    }
  };

  const handleAsk = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!token || !trimmed) return;

    setSending(true);
    try {
      const response = await askResearchQuestion(token, workspaceId, {
        question: trimmed,
        conversation_id: activeConvId,
        paper_ids: selectedPaperIds.length > 0 ? selectedPaperIds : null,
      });

      setQuestion("");
      const now = new Date().toISOString();
      const userMsg: MessageResponse = {
        id: `user-${response.message_id}`,
        conversation_id: response.conversation_id,
        role: "user",
        content: trimmed,
        citations: null,
        papers_used: null,
        confidence: null,
        evidence_assessment: null,
        insufficient_evidence: null,
        created_at: now,
      };
      const assistantMsg: MessageResponse = {
        id: response.message_id,
        conversation_id: response.conversation_id,
        role: "assistant",
        content: response.answer,
        citations: response.citations,
        papers_used: response.papers_used,
        confidence: response.confidence,
        evidence_assessment: response.evidence_assessment,
        insufficient_evidence: response.insufficient_evidence,
        created_at: response.created_at,
      };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setPanelCitations(response.citations);
      setActiveCitationTag(response.citations[0]?.source_tag ?? null);

      if (activeConvId !== response.conversation_id) {
        setActiveConvId(response.conversation_id);
        setSearchParams({ conversation: response.conversation_id });
        const refreshed = await listConversations(token, workspaceId);
        setConversations(refreshed);
      }
    } catch (err) {
      showToast(
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Failed to answer question.",
        "error",
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <AppShell
      title="Research Assistant"
      subtitle="Ask multi-paper questions strictly grounded in retrieved chunks with verified page citations."
      actions={
        <button
          type="button"
          onClick={handleNewConversation}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <MessageSquarePlus className="h-3.5 w-3.5" />
          New Chat
        </button>
      }
    >
      {loadingInit ? (
        <LoadingSkeleton rows={4} />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadWorkspaceChatData()} />
      ) : (
        <div className="grid gap-6 xl:grid-cols-12">
          {/* Conversations + Paper Filter */}
          <div className="space-y-4 xl:col-span-3">
            <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Paper Scope ({selectedPaperIds.length || "All"})
              </h2>
              {papers.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No completed papers in this workspace yet.
                </p>
              ) : (
                <div className="mt-2.5 max-h-44 space-y-1.5 overflow-y-auto">
                  {papers.map((p) => (
                    <label
                      key={p.id}
                      className="flex cursor-pointer items-start gap-2 rounded-lg p-1.5 text-xs hover:bg-slate-50"
                    >
                      <input
                        type="checkbox"
                        checked={selectedPaperIds.includes(p.id)}
                        onChange={() => togglePaperSelection(p.id)}
                        className="mt-0.5 rounded border-slate-300 text-indigo-600"
                      />
                      <span className="line-clamp-2 text-slate-700">
                        {p.title}
                      </span>
                    </label>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Conversations
              </h2>
              {conversations.length === 0 ? (
                <p className="mt-2 text-xs text-slate-500">
                  No saved conversations yet.
                </p>
              ) : (
                <ul className="mt-2.5 space-y-1.5">
                  {conversations.map((conv) => (
                    <li
                      key={conv.id}
                      className={`flex items-center justify-between gap-1 rounded-xl px-2.5 py-2 text-xs ${
                        activeConvId === conv.id
                          ? "bg-indigo-50 font-semibold text-indigo-800"
                          : "text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setActiveConvId(conv.id);
                          setSearchParams({ conversation: conv.id });
                        }}
                        className="min-w-0 flex-1 truncate text-left"
                      >
                        {conv.title}
                      </button>
                      <button
                        type="button"
                        aria-label={`Delete conversation ${conv.title}`}
                        onClick={() => void handleDeleteConversation(conv.id)}
                        className="rounded p-1 text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {/* Chat Thread */}
          <section className="flex min-h-[540px] flex-col rounded-2xl border border-slate-200 bg-white shadow-2xs xl:col-span-5">
            <div className="flex-1 space-y-4 overflow-y-auto p-5">
              {loadingMessages ? (
                <LoadingSkeleton rows={3} />
              ) : messages.length === 0 ? (
                <EmptyState
                  icon={<MessageSquareQuote className="h-6 w-6" />}
                  title="Ask across your research papers"
                  description="Every claim is verified against retrieved paper chunks. If evidence is missing, the assistant explicitly flags insufficient evidence."
                />
              ) : (
                messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`rounded-2xl p-4 text-sm ${
                      msg.role === "user"
                        ? "ml-8 bg-indigo-600 text-white"
                        : "mr-4 border border-slate-200 bg-slate-50 text-slate-900"
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider opacity-75">
                      <span>{msg.role === "user" ? "You" : "ResearchMesh"}</span>
                      {msg.confidence && (
                        <span>Confidence: {msg.confidence}</span>
                      )}
                    </div>

                    {msg.insufficient_evidence && (
                      <div className="mb-2 flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                        <span>Insufficient verified evidence in selected papers</span>
                      </div>
                    )}

                    <p className="whitespace-pre-wrap leading-relaxed">
                      {msg.content}
                    </p>

                    {msg.evidence_assessment && (
                      <p className="mt-2 text-xs text-slate-500">
                        {msg.evidence_assessment}
                      </p>
                    )}

                    {msg.citations && msg.citations.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-200/80 pt-2.5">
                        {msg.citations.map((cit) => (
                          <button
                            key={`${cit.source_tag}-${cit.chunk_id}`}
                            type="button"
                            onClick={() => {
                              setPanelCitations(msg.citations ?? []);
                              setActiveCitationTag(cit.source_tag);
                            }}
                            className="rounded-md bg-white px-2 py-0.5 font-mono text-xs font-medium text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50"
                          >
                            [{cit.source_tag}] {cit.paper_title.slice(0, 22)} · p.
                            {cit.page_number}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}

              {sending && (
                <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
                  <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
                  <span>
                    Retrieving chunks, calling Groq, and verifying citations…
                  </span>
                </div>
              )}
            </div>

            <form
              onSubmit={handleAsk}
              className="border-t border-slate-200 p-4"
            >
              <div className="flex gap-2">
                <input
                  type="text"
                  aria-label="Research question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question about your uploaded papers..."
                  className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
                />
                <button
                  type="submit"
                  disabled={sending || !question.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <Send className="h-4 w-4" />
                  Ask
                </button>
              </div>
            </form>
          </section>

          {/* Citation Viewer */}
          <div className="xl:col-span-4">
            <CitationPanel
              workspaceId={workspaceId}
              citations={panelCitations}
              activeCitationTag={activeCitationTag}
              onSelectTag={setActiveCitationTag}
            />
          </div>
        </div>
      )}
    </AppShell>
  );
}
