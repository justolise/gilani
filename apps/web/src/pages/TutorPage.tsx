import React, { useState, useEffect, useRef } from "react";
import { useParams, useSearchParams, useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import {
  Send,
  Bot,
  Sparkles,
  Plus,
  Search,
  Trash2,
  PanelLeft,
  PanelRight,
  Square,
  GraduationCap,
  FileText,
  AlertCircle,
  CheckCircle2,
  MessageSquare,
} from "lucide-react";
import { Button, Input, Modal, Drawer, Loader, Badge } from "../components/ui";
import { cn } from "../components/ui/cn";
import { MessageBubble, type Message as ChatMessage } from "../features/tutor/MessageBubble";
import type { ThreadResponse } from "../api/client";

export const TutorPage: React.FC = () => {
  const { threadId: paramThreadId } = useParams<{ threadId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { api } = useAuth();

  const requestedThreadId = paramThreadId || searchParams.get("thread");

  const [threads, setThreads] = useState<ThreadResponse[]>([]);
  const [fallbackThreadId, setFallbackThreadId] = useState<string | null>(null);
  const threadId = requestedThreadId || fallbackThreadId;
  const setThreadId = setFallbackThreadId;
  const [threadSearch, setThreadSearch] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loadingThreads, setLoadingThreads] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Panels
  const [showLeftPanel, setShowLeftPanel] = useState(true);
  const [showRightPanel, setShowRightPanel] = useState(true);
  const [mobileThreadsOpen, setMobileThreadsOpen] = useState(false);

  // Escalation modal
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escalateReason, setEscalateReason] = useState("");
  const [teacherEmail, setTeacherEmail] = useState("");
  const [escalating, setEscalating] = useState(false);
  const [escalateStatus, setEscalateStatus] = useState<string | null>(null);
  const [escalateError, setEscalateError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Load thread list once
  useEffect(() => {
    let ignore = false;
    async function loadThreads() {
      setLoadingThreads(true);
      try {
        const res = await api.listThreads();
        if (ignore) return;
        const list = res?.threads || [];
        setThreads(list);

        if (!requestedThreadId) {
          if (list.length > 0) {
            setThreadId(list[0].id);
            navigate(`/app/chat/${list[0].id}`, { replace: true });
          } else {
            const created = await api.createThread({ title: "New Study Session" });
            if (!ignore && created) {
              setThreads([created]);
              setThreadId(created.id);
              navigate(`/app/chat/${created.id}`, { replace: true });
            }
          }
        }
      } catch (err: unknown) {
        if (!ignore) {
          setError(err instanceof Error ? err.message : "Failed to load study conversations");
        }
      } finally {
        if (!ignore) setLoadingThreads(false);
      }
    }
    loadThreads();
    return () => {
      ignore = true;
    };
  }, [api, navigate, requestedThreadId, setThreadId]);

  // Load messages when active thread changes
  useEffect(() => {
    if (!threadId) return;
    let ignore = false;
    async function loadMsgs() {
      setLoadingMessages(true);
      setError(null);
      try {
        const messagesRes = await api.listMessages(threadId!);
        if (!ignore && messagesRes?.messages) {
          setMessages(
            messagesRes.messages.map((m) => ({
              id: m.id,
              role: m.role === "user" ? "user" : "assistant",
              content: m.content,
            })),
          );
        }
      } catch (err: unknown) {
        if (!ignore) {
          setError(err instanceof Error ? err.message : "Failed to load conversation history");
        }
      } finally {
        if (!ignore) setLoadingMessages(false);
      }
    }
    loadMsgs();
    return () => {
      ignore = true;
    };
  }, [api, threadId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleCreateThread = async () => {
    setError(null);
    try {
      const created = await api.createThread({ title: "New Study Session" });
      setThreads((prev) => [created, ...prev]);
      setThreadId(created.id);
      setMessages([]);
      setMobileThreadsOpen(false);
      navigate(`/app/chat/${created.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start new session");
    }
  };

  const handleDeleteThread = async (id: string) => {
    setError(null);
    try {
      await api.deleteThread(id);
      const remaining = threads.filter((t) => t.id !== id);
      setThreads(remaining);
      if (threadId === id) {
        if (remaining.length > 0) {
          setThreadId(remaining[0].id);
          navigate(`/app/chat/${remaining[0].id}`, { replace: true });
        } else {
          setThreadId(null);
          setMessages([]);
          navigate("/app/chat", { replace: true });
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to delete conversation");
    }
  };

  const handleStopStream = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
  };

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || !threadId || streaming) return;

    const userText = input.trim();
    setInput("");
    setError(null);

    const userMsg: ChatMessage = { id: `user-${Date.now()}`, role: "user", content: userText };
    const assistantMsgId = `assistant-${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: assistantMsgId, role: "assistant", content: "" },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);

    try {
      let fullAssistantText = "";
      await api.streamMessage(
        threadId,
        {
          messages: [{ role: "user", content: userText }],
          is_retry: false,
        },
        {
          onChunk: (delta) => {
            fullAssistantText += delta;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId ? { ...msg, content: fullAssistantText } : msg,
              ),
            );
          },
          onThreadTitle: (newTitle) => {
            setThreads((prev) =>
              prev.map((t) => (t.id === threadId ? { ...t, title: newTitle } : t)),
            );
          },
          onError: (errMessage) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      content: `Sorry, an error occurred: ${errMessage}`,
                    }
                  : msg,
              ),
            );
          },
          onDone: () => {
            setStreaming(false);
          },
        },
        controller.signal,
      );
    } catch (err: unknown) {
      if ((err as { name?: string })?.name !== "AbortError") {
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMsgId
              ? {
                  ...msg,
                  content:
                    "Sorry, an error occurred while streaming your explanation. Please check your connection or quota.",
                }
              : msg,
          ),
        );
      }
    } finally {
      abortRef.current = null;
      setStreaming(false);
    }
  };

  const handleEscalateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!threadId) return;
    setEscalating(true);
    setEscalateError(null);
    setEscalateStatus(null);

    try {
      let reviewerId: string | null = null;
      if (teacherEmail.trim()) {
        const teacher = await api.lookupTeacher(teacherEmail.trim());
        reviewerId = teacher.id;
      }
      const res = await api.escalateThread(threadId, {
        reason: escalateReason.trim() || null,
        reviewer_id: reviewerId,
      });
      setEscalateStatus(
        res.already_open
          ? "This study session already has an open teacher review request."
          : "Your question has been sent for teacher review. You will receive a notification when a teacher responds.",
      );
      setEscalateReason("");
      setTeacherEmail("");
    } catch (err: unknown) {
      setEscalateError(
        err instanceof Error ? err.message : "Could not submit teacher review request.",
      );
    } finally {
      setEscalating(false);
    }
  };

  const activeThread = threads.find((t) => t.id === threadId) ?? null;
  const filteredThreads = threads.filter((t) =>
    (t.title || "New Study Session").toLowerCase().includes(threadSearch.trim().toLowerCase()),
  );

  const renderThreadList = () => (
    <div className="flex flex-col h-full gap-3">
      <Button onClick={handleCreateThread} size="sm" className="w-full justify-center">
        <Plus className="size-4" />
        <span>New Conversation</span>
      </Button>

      <div className="relative">
        <Search className="size-3.5 text-foreground-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
        <Input
          type="search"
          placeholder="Search conversations..."
          value={threadSearch}
          onChange={(e) => setThreadSearch(e.target.value)}
          className="pl-8 py-1.5 text-xs"
        />
      </div>

      <div className="flex-1 overflow-y-auto space-y-1 pr-0.5">
        {loadingThreads ? (
          <div className="py-6">
            <Loader size="sm" text="Loading history..." />
          </div>
        ) : filteredThreads.length === 0 ? (
          <p className="text-xs text-foreground-muted text-center py-6">No conversations found.</p>
        ) : (
          filteredThreads.map((t) => {
            const isSelected = t.id === threadId;
            return (
              <div
                key={t.id}
                className={cn(
                  "flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs transition-colors group",
                  isSelected
                    ? "bg-primary text-primary-foreground font-semibold"
                    : "text-foreground hover:bg-surface-muted",
                )}
              >
                <button
                  type="button"
                  onClick={() => {
                    setThreadId(t.id);
                    setMobileThreadsOpen(false);
                    navigate(`/app/chat/${t.id}`);
                  }}
                  className="flex items-center gap-2 min-w-0 flex-1 text-left cursor-pointer"
                >
                  <MessageSquare className="size-3.5 shrink-0 opacity-80" />
                  <span className="truncate">{t.title || "New Study Session"}</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleDeleteThread(t.id)}
                  aria-label={`Delete ${t.title || "conversation"}`}
                  className={cn(
                    "p-1 rounded-md opacity-70 hover:opacity-100 transition-opacity cursor-pointer",
                    isSelected ? "hover:bg-primary-foreground/15" : "hover:text-danger",
                  )}
                >
                  <Trash2 className="size-3" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-[calc(100vh-8.5rem)] md:h-[calc(100vh-5.5rem)] max-w-7xl mx-auto gap-4">
      {/* Left: Desktop Thread Navigation */}
      {showLeftPanel && (
        <aside className="hidden lg:flex w-64 shrink-0 flex-col rounded-2xl border border-border bg-surface p-3.5">
          {renderThreadList()}
        </aside>
      )}

      {/* Centre: Conversation Workspace */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Compact Workspace Header */}
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setMobileThreadsOpen(true)}
              className="lg:hidden rounded-lg border border-border bg-surface p-2 text-foreground-muted hover:text-foreground"
              aria-label="Open conversations"
            >
              <PanelLeft className="size-4" />
            </button>
            <button
              type="button"
              onClick={() => setShowLeftPanel((v) => !v)}
              className="hidden lg:inline-flex rounded-lg border border-border bg-surface p-2 text-foreground-muted hover:text-foreground cursor-pointer"
              aria-label="Toggle conversation sidebar"
            >
              <PanelLeft className="size-4" />
            </button>
            <div className="min-w-0">
              <h1 className="text-base sm:text-lg font-bold font-serif tracking-tight text-foreground flex items-center gap-2 truncate">
                <Sparkles className="size-4 text-primary shrink-0" />
                <span className="truncate">{activeThread?.title || "AI Study Tutor"}</span>
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setEscalateStatus(null);
                setEscalateError(null);
                setEscalateOpen(true);
              }}
              disabled={!threadId}
            >
              <GraduationCap className="size-3.5" />
              <span className="hidden sm:inline">Request Teacher Review</span>
              <span className="sm:hidden">Ask Teacher</span>
            </Button>
            <button
              type="button"
              onClick={() => setShowRightPanel((v) => !v)}
              className="hidden xl:inline-flex rounded-lg border border-border bg-surface p-2 text-foreground-muted hover:text-foreground cursor-pointer"
              aria-label="Toggle learning context panel"
            >
              <PanelRight className="size-4" />
            </button>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-3 flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger"
          >
            <AlertCircle className="size-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto rounded-2xl border border-border bg-surface p-4 sm:p-5 shadow-xs space-y-4">
          {loadingMessages ? (
            <div className="py-12">
              <Loader text="Loading conversation..." />
            </div>
          ) : messages.length === 0 ? (
            <div className="text-center py-16 text-foreground-muted space-y-2">
              <Bot className="size-10 mx-auto stroke-1 opacity-60 text-primary" />
              <p className="text-sm font-medium text-foreground">
                Ready when you are. What concept are you revising?
              </p>
              <p className="text-xs text-foreground-muted max-w-md mx-auto">
                Ask about any topic in Mathematics, Sciences, Languages, or Humanities.
              </p>
            </div>
          ) : (
            messages.map((m, idx) => {
              const isLatestAssistant =
                streaming && m.role === "assistant" && idx === messages.length - 1;
              return <MessageBubble key={m.id} message={m} isStreaming={isLatestAssistant} />;
            })
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Composer */}
        <form onSubmit={handleSendMessage} className="mt-3 flex gap-2">
          <input
            type="text"
            placeholder="Ask a question or paste a problem (e.g. 'Solve 3x^2 - 5x + 2 = 0 with steps')..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={streaming || !threadId}
            className="flex-1 rounded-xl border border-border bg-surface px-4 py-3 text-sm text-foreground placeholder:text-foreground-muted outline-none transition-all focus:border-primary focus:ring-2 focus:ring-primary/30"
          />
          {streaming ? (
            <Button type="button" variant="danger" onClick={handleStopStream}>
              <Square className="size-4" />
              <span>Stop</span>
            </Button>
          ) : (
            <Button type="submit" disabled={!input.trim() || !threadId}>
              <Send className="size-4" />
              <span className="hidden sm:inline">Send</span>
            </Button>
          )}
        </form>
      </div>

      {/* Right: Collapsible Learning Context */}
      {showRightPanel && (
        <aside className="hidden xl:flex w-64 shrink-0 flex-col rounded-2xl border border-border bg-surface p-4 space-y-5">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
              Learning Context
            </h2>
            <div className="mt-2.5 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-foreground-muted">Subject</span>
                <Badge variant="neutral">{activeThread?.subject || "General"}</Badge>
              </div>
              {activeThread?.curriculum && (
                <div className="flex items-center justify-between">
                  <span className="text-foreground-muted">Curriculum</span>
                  <span className="font-medium text-foreground">{activeThread.curriculum}</span>
                </div>
              )}
            </div>
          </div>

          <div className="border-t border-border pt-4 space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
              Study Resources
            </h3>
            <Link
              to="/app/notes"
              className="flex items-center gap-2 rounded-xl border border-border p-2.5 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors"
            >
              <FileText className="size-4 text-primary" />
              <span>Manage Study Notes</span>
            </Link>
            <button
              type="button"
              onClick={() => {
                setEscalateStatus(null);
                setEscalateError(null);
                setEscalateOpen(true);
              }}
              className="w-full flex items-center gap-2 rounded-xl border border-border p-2.5 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
            >
              <GraduationCap className="size-4 text-primary" />
              <span>Escalate to Teacher</span>
            </button>
          </div>
        </aside>
      )}

      {/* Mobile Thread Drawer */}
      <Drawer
        isOpen={mobileThreadsOpen}
        onClose={() => setMobileThreadsOpen(false)}
        title="Conversations"
        position="left"
      >
        {renderThreadList()}
      </Drawer>

      {/* Teacher Review Escalation Modal */}
      <Modal
        isOpen={escalateOpen}
        onClose={() => setEscalateOpen(false)}
        title="Request Teacher Review"
        description="Send this study conversation to a verified teacher for human guidance."
      >
        <form onSubmit={handleEscalateSubmit} className="space-y-4">
          {escalateError && (
            <div className="rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
              {escalateError}
            </div>
          )}
          {escalateStatus && (
            <div className="flex items-start gap-2 rounded-xl border border-success/30 bg-success/10 p-3 text-xs text-success">
              <CheckCircle2 className="size-4 shrink-0 mt-0.5" />
              <span>{escalateStatus}</span>
            </div>
          )}

          <Input
            label="Specific Teacher Email (optional)"
            type="email"
            placeholder="teacher@school.ac.ke"
            value={teacherEmail}
            onChange={(e) => setTeacherEmail(e.target.value)}
            helperText="Leave blank to submit to the general teacher review queue."
          />

          <div className="space-y-1.5">
            <label className="block text-xs font-semibold text-foreground">
              What do you need help with?
            </label>
            <textarea
              rows={3}
              value={escalateReason}
              onChange={(e) => setEscalateReason(e.target.value)}
              placeholder="Explain where you got stuck or what you'd like verified..."
              className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground placeholder:text-foreground-muted focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setEscalateOpen(false)}
            >
              Close
            </Button>
            <Button type="submit" size="sm" disabled={escalating}>
              {escalating ? "Submitting..." : "Submit Request"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
