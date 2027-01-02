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
  Loader2,
  Paperclip,
  X,
  Image as ImageIcon,
  Camera,
  Mic,
  MicOff,
  Download,
  RotateCcw,
} from "lucide-react";
import { Button, Input, Modal, Drawer, Loader, Badge } from "../components/ui";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { cn } from "../components/ui/cn";
import {
  MessageBubble,
  type Message as ChatMessage,
  type MessageAttachment,
} from "../features/tutor/MessageBubble";
import { formatToolActivityLabel } from "../features/tutor/activityUtils";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage, getFriendlyStreamErrorMessage } from "../lib/errors";
import type { CitationAudit, CitationSource, ThreadResponse } from "../api/client";
import { trackFirstTutorMessage } from "../lib/analytics";

type StreamPhase =
  null | { kind: "thinking" } | { kind: "tool"; label: string } | { kind: "writing" };
type TutorActivityStep = {
  id: string;
  toolName?: string;
  label: string;
  status: "waiting" | "active" | "completed" | "error";
};

type ComposerAttachment = MessageAttachment & {
  id: string;
  sizeBytes: number;
  localFile: File;
  status: "uploading" | "ready" | "error";
  progress: number;
  error?: string;
};

function formatAttachmentSize(bytes?: number): string {
  if (!bytes || !Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function getAttachmentKind(filename: string): string {
  const extension = filename.split(".").pop()?.toUpperCase();
  return extension && extension !== filename.toUpperCase() ? extension : "FILE";
}

interface SpeechRecognitionResultEvent {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: { transcript?: string };
    };
  };
}

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

function extractAttachmentsFromParts(parts: unknown): MessageAttachment[] {
  if (!Array.isArray(parts)) return [];
  return parts
    .flatMap((part) => {
      if (!part || typeof part !== "object" || (part as { type?: string }).type !== "attachment") {
        return [];
      }
      const att = part as {
        file_id?: string;
        url?: string;
        filename?: string;
        content_type?: string;
        size_bytes?: number;
      };
      if (!att.file_id && !att.url) return [];
      return [
        {
          fileId: att.file_id,
          url: att.url || "",
          filename: att.filename || att.url?.split("/").pop()?.split("?")[0] || "attachment",
          contentType: att.content_type,
          sizeBytes: att.size_bytes,
        },
      ];
    })
    .slice(0, 5);
}

const CHAT_AUDIO_MIME_BY_EXTENSION: Record<string, string> = {
  mp3: "audio/mpeg",
  mpga: "audio/mpeg",
  m4a: "audio/mp4",
  mp4: "audio/mp4",
  wav: "audio/wav",
  webm: "audio/webm",
  ogg: "audio/ogg",
  oga: "audio/ogg",
  flac: "audio/flac",
  aac: "audio/aac",
};

function normalizeChatAttachmentFile(file: File): File {
  const extension = file.name.split(".").pop()?.toLowerCase() || "";
  const reported = file.type.trim().toLowerCase();
  const aliases: Record<string, string> = {
    "audio/mp3": "audio/mpeg",
    "audio/m4a": "audio/mp4",
  };
  const contentType =
    aliases[reported] ||
    (reported && reported !== "application/octet-stream"
      ? reported
      : CHAT_AUDIO_MIME_BY_EXTENSION[extension] || reported);
  if (!contentType || contentType === file.type) return file;
  return new File([file], file.name, { type: contentType });
}

export const TutorPage: React.FC = () => {
  const { threadId: paramThreadId } = useParams<{ threadId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { api, user, isQuotaExhausted } = useAuth();
  const messagesQuotaReached = isQuotaExhausted("messages");
  const toast = useToast();

  const requestedThreadId = paramThreadId || searchParams.get("thread");

  const [threads, setThreads] = useState<ThreadResponse[]>([]);
  const [threadsTotal, setThreadsTotal] = useState(0);
  const [loadingMoreThreads, setLoadingMoreThreads] = useState(false);
  const [fallbackThreadId, setFallbackThreadId] = useState<string | null>(null);
  const threadId = requestedThreadId || fallbackThreadId;
  const setThreadId = setFallbackThreadId;
  const [threadSearch, setThreadSearch] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [messageOffset, setMessageOffset] = useState(0);
  const [loadingOlderMessages, setLoadingOlderMessages] = useState(false);
  const [input, setInput] = useState("");
  const [loadingThreads, setLoadingThreads] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [expandedStepId, setExpandedStepId] = useState<string | null>(null);
  const [streamPhase, setStreamPhase] = useState<StreamPhase>(null);
  const [activitySteps, setActivitySteps] = useState<TutorActivityStep[]>([]);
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
  const streamFlushTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const docInputRef = useRef<HTMLInputElement>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const attachMenuRef = useRef<HTMLDivElement>(null);
  const textInputRef = useRef<HTMLTextAreaElement>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const dictationBaseRef = useRef("");
  const dictationFinalRef = useRef("");
  const dictationPartialRef = useRef("");
  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const [listening, setListening] = useState(false);
  const [quickSearchOpen, setQuickSearchOpen] = useState(false);
  const [quickSearchQuery, setQuickSearchQuery] = useState("");
  const [mobileContextOpen, setMobileContextOpen] = useState(false);

  useEffect(
    () => () => {
      if (streamFlushTimerRef.current) clearTimeout(streamFlushTimerRef.current);
      recognitionRef.current?.stop();
    },
    [],
  );

  useEffect(() => {
    const el = textInputRef.current;
    if (!el) return;
    el.style.height = "auto";
    if (input) {
      el.style.height = `${Math.min(el.scrollHeight, 176)}px`;
    }
  }, [input]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setQuickSearchQuery("");
        setQuickSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      recognitionRef.current?.stop();
    };
  }, []);
  const [attachments, setAttachments] = useState<ComposerAttachment[]>([]);
  const attachmentSequenceRef = useRef(0);
  const uploadingAttachment = attachments.some((item) => item.status === "uploading");
  const hasUnreadyAttachments = attachments.some((item) => item.status !== "ready");

  useEffect(() => {
    if (!attachMenuOpen) return;
    const handlePointerDown = (event: MouseEvent) => {
      if (attachMenuRef.current && !attachMenuRef.current.contains(event.target as Node)) {
        setAttachMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setAttachMenuOpen(false);
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [attachMenuOpen]);

  // Load thread list once (paginated)
  useEffect(() => {
    let ignore = false;
    async function loadThreads() {
      setLoadingThreads(true);
      try {
        const res = await api.listThreads({ limit: 20, offset: 0 });
        if (ignore) return;
        const list = res?.threads || [];
        setThreads(list);
        setThreadsTotal(res?.total ?? list.length);

        if (!requestedThreadId) {
          if (list.length > 0) {
            setThreadId(list[0].id);
            navigate(`/app/chat/${list[0].id}`, { replace: true });
          } else {
            const created = await api.createThread({ title: "New Study Session" });
            if (!ignore && created) {
              setThreads([created]);
              setThreadsTotal(1);
              setThreadId(created.id);
              navigate(`/app/chat/${created.id}`, { replace: true });
            }
          }
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load your study conversations.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoadingThreads(false);
      }
    }
    loadThreads();
    return () => {
      ignore = true;
    };
  }, [api, navigate, requestedThreadId, setThreadId, toast]);

  const handleLoadMoreThreads = async () => {
    if (loadingMoreThreads || threads.length >= threadsTotal) return;
    setLoadingMoreThreads(true);
    try {
      const res = await api.listThreads({ limit: 20, offset: threads.length });
      const next = res?.threads || [];
      setThreads((prev) => {
        const seen = new Set(prev.map((t) => t.id));
        return [...prev, ...next.filter((t) => !seen.has(t.id))];
      });
      if (res?.total !== undefined) setThreadsTotal(res.total);
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to load older conversations."));
    } finally {
      setLoadingMoreThreads(false);
    }
  };

  // Load latest messages page when active thread changes
  useEffect(() => {
    if (!threadId) return;
    let ignore = false;
    async function loadMsgs() {
      setLoadingMessages(true);
      setError(null);
      try {
        const pageSize = 50;
        const firstRes = await api.listMessages(threadId!, { limit: pageSize, offset: 0 });
        if (ignore) return;
        const total = firstRes?.total ?? firstRes?.messages?.length ?? 0;
        if (total > pageSize) {
          const tailOffset = Math.max(0, total - pageSize);
          const tailRes = await api.listMessages(threadId!, {
            limit: pageSize,
            offset: tailOffset,
          });
          if (ignore) return;
          setMessageOffset(tailOffset);
          setMessages(
            (tailRes?.messages || []).map((m) => ({
              id: m.id,
              role: m.role === "user" ? "user" : "assistant",
              content: m.content,
              attachment: extractAttachmentsFromParts((m as { parts?: unknown }).parts)[0],
              attachments: extractAttachmentsFromParts((m as { parts?: unknown }).parts),
              citations: m.citations as unknown as CitationSource[] | undefined,
              feedback:
                m.feedback_rating === 5
                  ? ("up" as const)
                  : m.feedback_rating === 1
                    ? ("down" as const)
                    : null,
            })),
          );
        } else {
          setMessageOffset(0);
          setMessages(
            (firstRes?.messages || []).map((m) => ({
              id: m.id,
              role: m.role === "user" ? "user" : "assistant",
              content: m.content,
              attachment: extractAttachmentsFromParts((m as { parts?: unknown }).parts)[0],
              attachments: extractAttachmentsFromParts((m as { parts?: unknown }).parts),
              citations: m.citations as unknown as CitationSource[] | undefined,
              feedback:
                m.feedback_rating === 5
                  ? ("up" as const)
                  : m.feedback_rating === 1
                    ? ("down" as const)
                    : null,
            })),
          );
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load conversation messages.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoadingMessages(false);
      }
    }
    loadMsgs();
    return () => {
      ignore = true;
    };
  }, [api, threadId, toast]);

  const handleLoadOlderMessages = async () => {
    if (!threadId || loadingOlderMessages || messageOffset <= 0) return;
    setLoadingOlderMessages(true);
    try {
      const pageSize = 50;
      const nextOffset = Math.max(0, messageOffset - pageSize);
      const limit = messageOffset - nextOffset;
      const res = await api.listMessages(threadId, { limit, offset: nextOffset });
      const older = (res?.messages || []).map((m) => {
        const attachments = extractAttachmentsFromParts((m as { parts?: unknown }).parts);
        return {
          id: m.id,
          role: (m.role === "user" ? "user" : "assistant") as "user" | "assistant",
          content: m.content,
          attachment: attachments[0],
          attachments,
          feedback:
            m.feedback_rating === 5
              ? ("up" as const)
              : m.feedback_rating === 1
                ? ("down" as const)
                : null,
        };
      });
      setMessages((prev) => [...older, ...prev]);
      setMessageOffset(nextOffset);
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to load older messages."));
    } finally {
      setLoadingOlderMessages(false);
    }
  };

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: streaming ? "auto" : "smooth" });
  }, [messages, streamPhase, streaming]);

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
      const msg = getFriendlyErrorMessage(err, "Could not start a new conversation.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleDeleteThread = async (id: string) => {
    setError(null);
    try {
      await api.deleteThread(id);
      const remaining = threads.filter((t) => t.id !== id);
      setThreads(remaining);
      toast.success("Conversation deleted.");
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
      const msg = getFriendlyErrorMessage(err, "Could not delete that conversation.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleStopStream = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
    setStreamPhase(null);
  };

  const runAssistantStream = async (
    historyMessages: ChatMessage[],
    initialAssistantId: string,
    isRetry: boolean,
    attachmentMeta?: MessageAttachment[],
  ) => {
    if (!threadId) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    setStreamPhase({ kind: "thinking" });
    setActivitySteps([]);

    let currentAssistantId = initialAssistantId;
    let fullAssistantText = "";
    let streamHadError = false;

    const flushStreamText = () => {
      if (streamFlushTimerRef.current) {
        clearTimeout(streamFlushTimerRef.current);
        streamFlushTimerRef.current = null;
      }
      const targetId = currentAssistantId;
      const latestText = fullAssistantText;
      setMessages((prev) =>
        prev.map((msg) => (msg.id === targetId ? { ...msg, content: latestText } : msg)),
      );
    };

    try {
      await api.streamMessage(
        threadId,
        {
          messages: historyMessages.map((m) => ({ role: m.role, content: m.content })),
          is_retry: isRetry,
          attachment_url: null,
          attachments: attachmentMeta?.length
            ? attachmentMeta.slice(0, 5).map((att) => ({
                file_id: att.fileId ?? null,
                url: att.url || null,
                filename: att.filename,
                content_type: att.contentType ?? null,
              }))
            : undefined,
        },
        {
          onStepStart: () => {
            setStreamPhase((prev) => (prev?.kind === "writing" ? prev : { kind: "thinking" }));
          },
          onBillingEstimate: (estimate) => {
            if (
              !Number.isSafeInteger(estimate.estimatedCredits) ||
              estimate.estimatedCredits < 0 ||
              !Number.isSafeInteger(estimate.includedCredits) ||
              estimate.includedCredits < 0 ||
              !Number.isSafeInteger(estimate.purchasedCredits) ||
              estimate.purchasedCredits < 0
            ) {
              return;
            }
            setMessages((prev) =>
              prev.map((message) =>
                message.id === currentAssistantId
                  ? { ...message, billingEstimate: estimate }
                  : message,
              ),
            );
          },
          onActivity: ({ activityId, label, status }) => {
            if (
              typeof activityId !== "string" ||
              !activityId ||
              typeof label !== "string" ||
              !label.trim() ||
              !["waiting", "active", "completed", "error"].includes(status)
            ) {
              return;
            }
            const id = activityId.slice(0, 100);
            setActivitySteps((prev) => {
              const step = { id, label: label.trim().slice(0, 160), status };
              const existingIndex = prev.findIndex((item) => item.id === id);
              if (existingIndex < 0) return [...prev, step];
              return prev.map((item, index) => (index === existingIndex ? step : item));
            });
          },
          onToolCall: ({ toolCallId, toolName }) => {
            if (
              typeof toolCallId !== "string" ||
              !toolCallId ||
              toolCallId.length > 100 ||
              typeof toolName !== "string"
            ) {
              return;
            }
            const label = formatToolActivityLabel(toolName);
            if (!label) return;
            setStreamPhase({ kind: "tool", label });
            setActivitySteps((prev) => {
              const id = `tool-${toolCallId}`;
              const step = { id, toolName, label, status: "active" as const };
              const existingIndex = prev.findIndex((item) => item.id === id);
              if (existingIndex < 0) return [...prev, step];
              return prev.map((item, index) => (index === existingIndex ? step : item));
            });
          },
          onToolResult: ({ toolCallId, toolName, ok }) => {
            if (
              typeof toolCallId !== "string" ||
              !toolCallId ||
              toolCallId.length > 100 ||
              typeof toolName !== "string"
            ) {
              return;
            }
            if (!formatToolActivityLabel(toolName)) return;
            setActivitySteps((prev) =>
              prev.map((step) =>
                step.id === `tool-${toolCallId}`
                  ? {
                      ...step,
                      status: ok === false ? "error" : "completed",
                    }
                  : step,
              ),
            );
            setStreamPhase({ kind: "thinking" });
          },
          onToolStatus: ({ toolName, status }) => {
            if (status === "unavailable") {
              if (typeof toolName !== "string") return;
              const label = formatToolActivityLabel(toolName);
              if (!label) return;
              setActivitySteps((prev) => {
                let updated = false;
                const next = [...prev]
                  .reverse()
                  .map((step) => {
                    if (!updated && step.toolName === toolName && step.status === "active") {
                      updated = true;
                      return { ...step, status: "error" as const };
                    }
                    return step;
                  })
                  .reverse();
                return updated
                  ? next
                  : [...next, { id: `tool-status-${toolName}`, toolName, label, status: "error" }];
              });
            }
          },
          onChunk: (delta) => {
            setStreamPhase({ kind: "writing" });
            setActivitySteps((prev) =>
              prev.map((step) =>
                step.id === "thinking" && step.status === "active"
                  ? { ...step, status: "completed" }
                  : step,
              ),
            );
            fullAssistantText += delta;
            if (!streamFlushTimerRef.current) {
              streamFlushTimerRef.current = setTimeout(flushStreamText, 24);
            }
          },
          onMessageId: (persistedId) => {
            const prevId = currentAssistantId;
            if (streamFlushTimerRef.current) {
              clearTimeout(streamFlushTimerRef.current);
              streamFlushTimerRef.current = null;
            }
            currentAssistantId = persistedId;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === prevId ? { ...msg, id: persistedId, content: fullAssistantText } : msg,
              ),
            );
          },
          onThreadTitle: (newTitle) => {
            setThreads((prev) =>
              prev.map((t) => (t.id === threadId ? { ...t, title: newTitle } : t)),
            );
          },
          onSources: (sources) => {
            setMessages((prev) =>
              prev.map((msg) => {
                if (msg.id !== currentAssistantId) return msg;
                const merged = [...(msg.citations ?? []), ...sources];
                const seen = new Set<string>();
                return {
                  ...msg,
                  citations: merged.filter((source) => {
                    const key =
                      source.id ??
                      source.citation_id ??
                      source.url ??
                      source.source_url ??
                      source.title;
                    if (seen.has(key)) return false;
                    seen.add(key);
                    return true;
                  }),
                };
              }),
            );
          },
          onCitationAudit: (citationAudit: CitationAudit) => {
            setMessages((prev) =>
              prev.map((msg) => (msg.id === currentAssistantId ? { ...msg, citationAudit } : msg)),
            );
          },
          onError: (errMessage) => {
            streamHadError = true;
            const friendly = getFriendlyStreamErrorMessage(
              errMessage,
              "GilaniAI could not finish this response. Please try again.",
            );
            toast.error(friendly);
            const targetId = currentAssistantId;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === targetId
                  ? {
                      ...msg,
                      content: fullAssistantText.trim() ? fullAssistantText : friendly,
                    }
                  : msg,
              ),
            );
          },
          onDone: () => {
            flushStreamText();
            if (!streamHadError && fullAssistantText.trim()) {
              trackFirstTutorMessage(user?.id ?? "anonymous");
            }
            setStreaming(false);
            setStreamPhase(null);
          },
        },
        controller.signal,
      );
    } catch (err: unknown) {
      if ((err as { name?: string })?.name !== "AbortError") {
        const friendly = getFriendlyErrorMessage(
          err,
          "Could not stream the explanation. Please check your connection and try again.",
        );
        toast.error(friendly);
        const targetId = currentAssistantId;
        setMessages((prev) =>
          prev.map((msg) => (msg.id === targetId ? { ...msg, content: friendly } : msg)),
        );
      }
    } finally {
      flushStreamText();
      abortRef.current = null;
      setStreaming(false);
      setStreamPhase(null);
    }
  };

  const performAttachmentUpload = async (id: string, file: File) => {
    try {
      const uploaded = await api.uploadChatAttachment(file, (progress) => {
        setAttachments((prev) =>
          prev.map((item) => (item.id === id ? { ...item, progress } : item)),
        );
      });
      setAttachments((prev) =>
        prev.map((item) =>
          item.id === id
            ? {
                ...item,
                fileId: uploaded.file_id,
                filename: uploaded.filename,
                url: uploaded.url,
                contentType: uploaded.content_type || file.type,
                sizeBytes: uploaded.size_bytes || file.size,
                status: "ready",
                progress: 100,
                error: undefined,
              }
            : item,
        ),
      );
      toast.success(`Attached ${uploaded.filename}.`);
      window.setTimeout(() => textInputRef.current?.focus(), 0);
    } catch (err: unknown) {
      const message = getFriendlyErrorMessage(err, "Could not upload attachment.");
      setAttachments((prev) =>
        prev.map((item) =>
          item.id === id ? { ...item, status: "error", progress: 0, error: message } : item,
        ),
      );
      toast.error(message);
    }
  };

  const uploadAttachmentFile = async (file: File) => {
    const uploadFile = normalizeChatAttachmentFile(file);
    attachmentSequenceRef.current += 1;
    const id = `attachment-${attachmentSequenceRef.current}`;
    const previewUrl = uploadFile.type.startsWith("image/")
      ? URL.createObjectURL(uploadFile)
      : undefined;
    setAttachments((prev) => [
      ...prev,
      {
        id,
        filename: file.name,
        url: "",
        contentType: uploadFile.type,
        sizeBytes: uploadFile.size,
        previewUrl,
        localFile: uploadFile,
        status: "uploading",
        progress: 0,
      },
    ]);
    await performAttachmentUpload(id, uploadFile);
  };

  const handleRetryAttachment = (item: ComposerAttachment) => {
    setAttachments((prev) =>
      prev.map((entry) =>
        entry.id === item.id
          ? { ...entry, status: "uploading", progress: 0, error: undefined }
          : entry,
      ),
    );
    void performAttachmentUpload(item.id, item.localFile);
  };

  const handleRemoveAttachment = (id: string) => {
    setAttachments((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
  };

  const handleAttachmentSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    if (!files.length) return;
    const remaining = 5 - attachments.length;
    if (remaining <= 0) {
      toast.error("You can attach up to 5 files per message.");
      return;
    }
    if (files.length > remaining)
      toast.info(`Only the first ${remaining} file(s) were added (max 5).`);
    await Promise.all(files.slice(0, remaining).map((file) => uploadAttachmentFile(file)));
  };

  const handleComposerPaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    if (streaming || !threadId || attachments.length >= 5 || messagesQuotaReached) return;
    const items = e.clipboardData?.items;
    if (!items) return;
    for (const item of Array.from(items)) {
      if (item.type.startsWith("image/")) {
        const file = item.getAsFile();
        if (file) {
          e.preventDefault();
          const ext = file.type.split("/")[1] || "png";
          const namedFile =
            file.name && file.name !== "image.png"
              ? file
              : new File([file], `pasted-image.${ext}`, { type: file.type });
          void uploadAttachmentFile(namedFile);
          return;
        }
      }
    }
  };

  const speechRecognitionCtor =
    typeof window !== "undefined"
      ? (
          window as unknown as {
            SpeechRecognition?: new () => SpeechRecognitionInstance;
            webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
          }
        ).SpeechRecognition ||
        (
          window as unknown as {
            webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
          }
        ).webkitSpeechRecognition
      : undefined;

  const toggleDictation = () => {
    if (!speechRecognitionCtor) {
      toast.error("Voice dictation is not supported in this browser.");
      return;
    }
    if (listening) {
      recognitionRef.current?.stop();
      return;
    }
    try {
      dictationBaseRef.current = input.trimEnd();
      dictationFinalRef.current = "";
      dictationPartialRef.current = "";
      const recognition = new speechRecognitionCtor();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = "en-US";
      recognition.onresult = (event: SpeechRecognitionResultEvent) => {
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          const transcript = result?.[0]?.transcript?.trim() ?? "";
          if (!transcript) continue;
          if (result.isFinal) {
            dictationFinalRef.current = [dictationFinalRef.current, transcript]
              .filter(Boolean)
              .join(" ")
              .trim();
            dictationPartialRef.current = "";
          } else {
            dictationPartialRef.current = transcript;
          }
        }
        setInput(
          [dictationBaseRef.current, dictationFinalRef.current, dictationPartialRef.current]
            .filter(Boolean)
            .join(" "),
        );
      };
      recognition.onerror = () => {
        dictationPartialRef.current = "";
        setListening(false);
      };
      recognition.onend = () => {
        dictationPartialRef.current = "";
        setInput([dictationBaseRef.current, dictationFinalRef.current].filter(Boolean).join(" "));
        setListening(false);
      };
      recognitionRef.current = recognition;
      recognition.start();
      setListening(true);
    } catch {
      setListening(false);
      toast.error("Could not start microphone dictation.");
    }
  };

  const handleExportSession = () => {
    if (!threadId || messages.length === 0) return;
    const title = activeThread?.title || "GilaniAI Study Session";
    const lines: string[] = [
      `# ${title}`,
      "",
      activeThread?.subject ? `- **Subject:** ${activeThread.subject}` : "",
      activeThread?.curriculum ? `- **Curriculum:** ${activeThread.curriculum}` : "",
      `- **Exported:** ${new Date().toLocaleString()}`,
      "",
      "---",
      "",
    ].filter(Boolean);

    for (const msg of messages) {
      const speaker = msg.role === "user" ? "Student" : "GilaniAI";
      lines.push(`### ${speaker}`);
      const messageAttachments = msg.attachments ?? (msg.attachment ? [msg.attachment] : []);
      for (const item of messageAttachments) lines.push(`_Attachment: ${item.filename}_`);
      lines.push(msg.content || "");
      lines.push("");
    }

    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const slug = title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/(^-|-$)/g, "");
    a.href = url;
    a.download = `${slug || "gilani-study-session"}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast.success("Study session exported as Markdown.");
  };

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (
      messagesQuotaReached ||
      (!input.trim() && attachments.length === 0) ||
      !threadId ||
      streaming ||
      hasUnreadyAttachments
    )
      return;

    const currentAttachments: MessageAttachment[] = attachments.map((item) => ({
      fileId: item.fileId,
      filename: item.filename,
      url: item.url,
      contentType: item.contentType,
      previewUrl: item.previewUrl,
      sizeBytes: item.sizeBytes,
    }));
    const userText =
      input.trim() ||
      `Please review and help me with ${currentAttachments.map((item) => item.filename).join(", ")}.`;
    setInput("");
    setAttachments([]);
    setError(null);

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: userText,
      attachment: currentAttachments[0],
      attachments: currentAttachments,
    };
    const assistantMsgId = `assistant-${Date.now() + 1}`;
    const nextHistory = [...messages, userMsg];
    setMessages([...nextHistory, { id: assistantMsgId, role: "assistant", content: "" }]);

    await runAssistantStream(nextHistory, assistantMsgId, false, currentAttachments);
  };

  const handleRetryLast = async () => {
    if (messagesQuotaReached || !threadId || streaming) return;
    const lastUserIdx = [...messages].reverse().findIndex((m) => m.role === "user");
    if (lastUserIdx === -1) return;
    const actualUserIdx = messages.length - 1 - lastUserIdx;
    const historyUpToUser = messages.slice(0, actualUserIdx + 1);

    toast.info("Regenerating response…");
    const assistantMsgId = `assistant-${Date.now()}`;
    setError(null);
    setMessages([...historyUpToUser, { id: assistantMsgId, role: "assistant", content: "" }]);
    await runAssistantStream(historyUpToUser, assistantMsgId, true);
  };

  const handleEditUserMessage = async (messageId: string, newContent: string) => {
    if (messagesQuotaReached || !threadId || streaming) return;
    const idx = messages.findIndex((m) => m.id === messageId);
    if (idx === -1) return;

    setError(null);
    try {
      let targetUuid = messageId;
      if (targetUuid.startsWith("user-")) {
        const userOrdinal = messages.slice(0, idx + 1).filter((m) => m.role === "user").length - 1;
        const serverMsgs = await api.listMessages(threadId);
        const serverUsers = (serverMsgs?.messages ?? []).filter((m) => m.role === "user");
        if (serverUsers[userOrdinal]) {
          targetUuid = serverUsers[userOrdinal].id;
        }
      }

      if (!targetUuid.startsWith("user-")) {
        await api.editMessage(threadId, targetUuid, { content: newContent });
      }

      const updatedUserMsg: ChatMessage = { ...messages[idx], id: targetUuid, content: newContent };
      const truncatedHistory = [...messages.slice(0, idx), updatedUserMsg];
      const assistantMsgId = `assistant-${Date.now()}`;
      toast.info("Message updated. Regenerating response…");
      setMessages([...truncatedHistory, { id: assistantMsgId, role: "assistant", content: "" }]);
      await runAssistantStream(truncatedHistory, assistantMsgId, true);
    } catch (err: unknown) {
      const friendly = getFriendlyErrorMessage(err, "Could not update and resend your message.");
      toast.error(friendly);
    }
  };

  const handleFeedback = async (messageId: string, vote: "up" | "down") => {
    if (!threadId) return;
    const previous = messages.find((m) => m.id === messageId)?.feedback ?? null;
    setMessages((prev) => prev.map((m) => (m.id === messageId ? { ...m, feedback: vote } : m)));

    try {
      let targetUuid = messageId;
      if (targetUuid.startsWith("assistant-")) {
        const localAssistant = messages.find((m) => m.id === messageId);
        const localContent = localAssistant?.content.trim();
        const serverMsgs = await api.listMessages(threadId);
        const persistedAssistant = [...(serverMsgs?.messages ?? [])]
          .reverse()
          .find(
            (m) =>
              m.role === "assistant" && Boolean(localContent) && m.content.trim() === localContent,
          );

        // A streamed assistant message can appear in the UI before it is
        // persisted. Never submit a temporary client-side ID to the UUID API.
        if (!persistedAssistant) {
          setMessages((prev) =>
            prev.map((m) => (m.id === messageId ? { ...m, feedback: previous } : m)),
          );
          toast.info("This response is still being saved. Please try again in a moment.");
          return;
        }
        targetUuid = persistedAssistant.id;
      }

      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(targetUuid)) {
        setMessages((prev) =>
          prev.map((m) => (m.id === messageId ? { ...m, feedback: previous } : m)),
        );
        toast.error(
          "Could not identify the saved response. Please refresh the conversation and try again.",
        );
        return;
      }

      setMessages((prev) => prev.map((m) => (m.id === messageId ? { ...m, id: targetUuid } : m)));
      await api.submitFeedback(threadId, targetUuid, {
        rating: vote === "up" ? 5 : 1,
      });
      toast.success(
        vote === "up" ? "Thanks for your feedback!" : "Feedback recorded. We'll work to improve.",
      );
    } catch (err: unknown) {
      setMessages((prev) =>
        prev.map((m) => (m.id === messageId ? { ...m, feedback: previous } : m)),
      );
      toast.error(getFriendlyErrorMessage(err, "Could not save your feedback."));
    }
  };

  const openEscalateModal = () => {
    setEscalateStatus(null);
    setEscalateError(null);
    setEscalateOpen(true);
    toast.info("Request teacher review below.");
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
      const msg = res.already_open
        ? "This study session already has an open teacher review request."
        : "Your question has been sent for teacher review. You will be notified when a teacher responds.";
      setEscalateStatus(msg);
      toast.success(msg);
      setEscalateReason("");
      setTeacherEmail("");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not submit teacher review request.");
      setEscalateError(msg);
      toast.error(msg);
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
        {!loadingThreads && threads.length < threadsTotal && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleLoadMoreThreads}
            disabled={loadingMoreThreads}
            className="w-full mt-2 text-xs"
          >
            {loadingMoreThreads
              ? "Loading..."
              : `Load more chats (${threadsTotal - threads.length})`}
          </Button>
        )}
      </div>
    </div>
  );

  return (
    <div className="app-tutor-workspace flex h-[calc(100dvh-8.5rem)] md:h-[calc(100dvh-5.5rem)] max-w-7xl mx-auto gap-4">
      {/* Left: Desktop Thread Navigation */}
      {showLeftPanel && (
        <aside className="hidden lg:flex w-64 shrink-0 flex-col rounded-2xl border border-border bg-surface p-3.5">
          <ErrorBoundary inline sectionName="Conversation list">
            {renderThreadList()}
          </ErrorBoundary>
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
            <button
              type="button"
              onClick={() => {
                setQuickSearchQuery("");
                setQuickSearchOpen(true);
              }}
              aria-label="Quick search conversations (Ctrl+K)"
              title="Quick search conversations (Ctrl+K)"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-foreground-muted hover:text-foreground cursor-pointer"
            >
              <Search className="size-3.5" />
              <kbd className="text-[10px] font-mono opacity-75">Ctrl+K</kbd>
            </button>
            <Button
              variant="outline"
              size="sm"
              onClick={handleExportSession}
              disabled={!threadId || messages.length === 0}
              aria-label="Export study session"
              title="Export study session as Markdown"
            >
              <Download className="size-3.5" />
              <span className="hidden md:inline">Export</span>
            </Button>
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
            <button
              type="button"
              onClick={() => setMobileContextOpen(true)}
              className="xl:hidden rounded-lg border border-border bg-surface p-2 text-foreground-muted hover:text-foreground cursor-pointer"
              aria-label="Open learning context"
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
        <div className="flex-1 overflow-y-auto overflow-x-hidden bg-background px-1 sm:px-3 py-2 space-y-5">
          {!loadingMessages && messageOffset > 0 && (
            <div className="flex justify-center pb-1">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleLoadOlderMessages}
                disabled={loadingOlderMessages}
                className="text-xs"
              >
                {loadingOlderMessages
                  ? "Loading older messages..."
                  : `Load older messages (${messageOffset} earlier)`}
              </Button>
            </div>
          )}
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
            (() => {
              let lastAssistantIdx = -1;
              for (let i = messages.length - 1; i >= 0; i--) {
                if (messages[i].role === "assistant") {
                  lastAssistantIdx = i;
                  break;
                }
              }
              return messages.map((m, idx) => {
                const isLatestAssistant =
                  streaming && m.role === "assistant" && idx === messages.length - 1;
                if (
                  isLatestAssistant &&
                  !m.content &&
                  streamPhase &&
                  streamPhase.kind !== "writing"
                ) {
                  return null;
                }
                return (
                  <MessageBubble
                    key={m.id}
                    message={m}
                    isStreaming={isLatestAssistant}
                    isLastAssistant={idx === lastAssistantIdx}
                    disabledActions={streaming}
                    disabledAiActions={messagesQuotaReached}
                    onFeedback={handleFeedback}
                    onRetry={handleRetryLast}
                    onEscalate={openEscalateModal}
                    onEditUserMessage={handleEditUserMessage}
                  />
                );
              });
            })()
          )}
          {streaming && (streamPhase?.kind !== "writing" || activitySteps.length > 0) && (
            <div aria-label="Tutor tool activity" aria-live="polite" className="space-y-1.5 py-1">
              {(activitySteps.length > 0
                ? activitySteps
                : [{ id: "thinking", label: "Thinking…", status: "active" as const }]
              ).map((step) => {
                const isOpen = expandedStepId === step.id;
                return (
                  <div key={step.id} className="text-xs">
                    {step.id === "thinking" ? (
                      <span className="activity-shimmer font-medium">{step.label}</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedStepId((prev) => (prev === step.id ? null : step.id))
                        }
                        className="flex items-center gap-1.5 text-left cursor-pointer hover:opacity-85"
                        aria-expanded={isOpen}
                      >
                        {step.status === "completed" ? (
                          <CheckCircle2 aria-hidden="true" className="size-3.5 text-success" />
                        ) : step.status === "error" ? (
                          <AlertCircle aria-hidden="true" className="size-3.5 text-danger" />
                        ) : null}
                        <span
                          className={
                            step.status === "active" || step.status === "waiting"
                              ? "activity-shimmer font-medium"
                              : "font-medium"
                          }
                        >
                          {step.label}
                        </span>
                      </button>
                    )}
                    {isOpen && step.id !== "thinking" && (
                      <p className="mt-1 pl-2 text-[11px] text-foreground-muted">
                        Status: {step.status}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Composer */}
        <div className="mt-3 space-y-2">
          {attachments.length > 0 && (
            <div className="flex flex-wrap items-center gap-2">
              {attachments.map((item) => (
                <div
                  key={item.id}
                  className={cn(
                    "relative inline-flex min-w-0 max-w-full items-center gap-2 rounded-xl border bg-surface px-2.5 py-2 shadow-xs sm:max-w-65",
                    item.status === "error" ? "border-danger/50 bg-danger/5" : "border-border",
                  )}
                >
                  {item.previewUrl ? (
                    <img
                      src={item.previewUrl}
                      alt={item.filename}
                      className="size-12 shrink-0 rounded-lg object-cover"
                    />
                  ) : (
                    <div className="flex size-12 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <FileText className="size-5" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-semibold text-foreground">
                      {item.filename}
                    </p>
                    <p className="truncate text-[10px] font-medium uppercase tracking-wider text-foreground-muted">
                      {[getAttachmentKind(item.filename), formatAttachmentSize(item.sizeBytes)]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                    {item.status === "uploading" && (
                      <div
                        className="mt-1.5 h-1 overflow-hidden rounded-full bg-surface-muted"
                        role="progressbar"
                        aria-label={`Uploading ${item.filename}`}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={item.progress}
                      >
                        <div
                          className="h-full rounded-full bg-primary transition-[width]"
                          style={{ width: `${item.progress}%` }}
                        />
                      </div>
                    )}
                    {item.status === "ready" && (
                      <p className="mt-1 flex items-center gap-1 text-[10px] font-medium text-success">
                        <CheckCircle2 className="size-3" /> Ready
                      </p>
                    )}
                    {item.status === "error" && (
                      <p
                        className="mt-1 flex items-center gap-1 text-[10px] font-medium text-danger"
                        role="alert"
                      >
                        <AlertCircle className="size-3 shrink-0" /> {item.error || "Upload failed"}
                      </p>
                    )}
                  </div>
                  {item.status === "uploading" ? (
                    <Loader2
                      className="size-4 shrink-0 animate-spin text-primary"
                      aria-label="Uploading"
                    />
                  ) : item.status === "error" ? (
                    <button
                      type="button"
                      onClick={() => handleRetryAttachment(item)}
                      aria-label={`Retry upload of ${item.filename}`}
                      className="app-touch-target inline-flex size-10 items-center justify-center rounded-lg text-primary hover:bg-primary/10 cursor-pointer"
                    >
                      <RotateCcw className="size-3.5" />
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => handleRemoveAttachment(item.id)}
                    aria-label={`Remove ${item.filename}`}
                    className="app-touch-target inline-flex size-10 items-center justify-center rounded-lg text-foreground-muted hover:text-danger hover:bg-danger/10 transition-colors cursor-pointer"
                  >
                    <X className="size-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {messagesQuotaReached && (
            <div
              role="alert"
              className="mb-2 rounded-xl border border-warning/30 bg-warning/10 p-3 text-xs text-foreground"
            >
              You have used all your tutor messages for today. Your message quota resets at midnight
              EAT.
            </div>
          )}
          <form
            onSubmit={handleSendMessage}
            className="rounded-2xl border border-border bg-surface shadow-sm transition-all focus-within:border-primary/60 focus-within:ring-2 focus-within:ring-primary/20"
          >
            <input
              ref={docInputRef}
              type="file"
              accept=".pdf,.txt,.md,.docx,.xlsx,.ods,.csv,.tsv,.png,.jpg,.jpeg,.webp,.gif,.mp3,.mpga,.m4a,.mp4,.wav,.webm,.ogg,.oga,.flac,.aac,audio/*"
              onChange={handleAttachmentSelect}
              multiple
              className="hidden"
            />
            <input
              ref={photoInputRef}
              type="file"
              accept="image/*"
              onChange={handleAttachmentSelect}
              multiple
              className="hidden"
            />
            <input
              ref={cameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              onChange={handleAttachmentSelect}
              className="hidden"
            />
            <textarea
              ref={textInputRef}
              rows={1}
              aria-label="Message for AI Tutor"
              aria-keyshortcuts="Enter Shift+Enter"
              placeholder={
                messages.length === 0 ? "How can I help you study today?" : "Reply to Gilani..."
              }
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onPaste={handleComposerPaste}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  if (
                    (input.trim() || attachments.length > 0) &&
                    threadId &&
                    !streaming &&
                    !uploadingAttachment &&
                    !messagesQuotaReached
                  ) {
                    e.currentTarget.form?.requestSubmit();
                  }
                }
              }}
              disabled={streaming || !threadId || messagesQuotaReached}
              className="w-full max-h-44 resize-none overflow-y-auto bg-transparent px-4 pt-3.5 pb-1.5 text-sm text-foreground placeholder:text-foreground-muted outline-none disabled:opacity-50"
            />
            <div className="flex items-center justify-between px-3 pb-2.5 pt-1">
              <div className="flex items-center gap-2">
                <div ref={attachMenuRef} className="relative shrink-0">
                  {attachMenuOpen && (
                    <div
                      role="menu"
                      aria-label="Attachment options"
                      className="absolute bottom-full left-0 mb-2 w-44 rounded-xl border border-border bg-card p-1.5 shadow-lg z-30"
                    >
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setAttachMenuOpen(false);
                          docInputRef.current?.click();
                        }}
                        className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
                      >
                        <FileText className="size-4 text-primary shrink-0" />
                        <span>Document</span>
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setAttachMenuOpen(false);
                          photoInputRef.current?.click();
                        }}
                        className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
                      >
                        <ImageIcon className="size-4 text-primary shrink-0" />
                        <span>Photo</span>
                      </button>
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setAttachMenuOpen(false);
                          cameraInputRef.current?.click();
                        }}
                        className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
                      >
                        <Camera className="size-4 text-primary shrink-0" />
                        <span>Camera</span>
                      </button>
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => setAttachMenuOpen((prev) => !prev)}
                    disabled={
                      streaming || !threadId || attachments.length >= 5 || messagesQuotaReached
                    }
                    aria-label="Attach document, photo, or camera"
                    aria-expanded={attachMenuOpen}
                    title="Attach document, photo, or camera"
                    className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted disabled:opacity-50 transition-colors cursor-pointer"
                  >
                    {uploadingAttachment ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <Paperclip className="size-4" />
                    )}
                  </button>
                </div>
                {speechRecognitionCtor && (
                  <button
                    type="button"
                    onClick={toggleDictation}
                    disabled={streaming || !threadId || messagesQuotaReached}
                    aria-label={listening ? "Stop voice dictation" : "Start voice dictation"}
                    title={listening ? "Stop voice dictation" : "Voice dictation"}
                    className={cn(
                      "app-touch-target inline-flex size-11 items-center justify-center rounded-lg transition-colors cursor-pointer disabled:opacity-50",
                      listening
                        ? "bg-danger/15 text-danger animate-pulse"
                        : "text-foreground-muted hover:text-foreground hover:bg-surface-muted",
                    )}
                  >
                    {listening ? <MicOff className="size-4" /> : <Mic className="size-4" />}
                  </button>
                )}
                <span className="hidden sm:inline text-[11px] text-foreground-muted/70">
                  Enter to send · Shift+Enter for new line
                </span>
              </div>

              {streaming ? (
                <button
                  type="button"
                  onClick={handleStopStream}
                  aria-label="Stop generating"
                  title="Stop generating"
                  className="inline-flex size-8 items-center justify-center rounded-xl bg-danger text-white hover:bg-danger/90 transition-colors cursor-pointer"
                >
                  <Square className="size-3.5 fill-current" />
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={
                    messagesQuotaReached ||
                    (!input.trim() && attachments.length === 0) ||
                    !threadId ||
                    hasUnreadyAttachments
                  }
                  aria-label="Send message"
                  title="Send message"
                  className="inline-flex size-8 items-center justify-center rounded-xl bg-primary text-white hover:bg-primary/90 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer"
                >
                  <Send className="size-3.5" />
                </button>
              )}
            </div>
          </form>
          <p className="text-center text-[11px] text-foreground-muted">
            <a
              href="https://gilaniai.site/faq/#can-the-ai-make-mistakes"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-foreground underline-offset-2 hover:underline transition-colors"
            >
              GilaniAI can make mistakes. Always verify important formulas and exam answers.
            </a>
          </p>
        </div>
      </div>

      {/* Right: Collapsible Learning Context */}
      {showRightPanel && (
        <aside className="hidden xl:flex w-64 shrink-0 flex-col rounded-2xl border border-border bg-surface p-4 space-y-5">
          <ErrorBoundary inline sectionName="Learning context">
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
          </ErrorBoundary>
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

      {/* Mobile / Tablet Learning Context Drawer (< xl) */}
      <Drawer
        isOpen={mobileContextOpen}
        onClose={() => setMobileContextOpen(false)}
        title="Learning Context"
        position="right"
      >
        <div className="space-y-5">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
              Session Details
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
              onClick={() => setMobileContextOpen(false)}
              className="flex items-center gap-2 rounded-xl border border-border p-2.5 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors"
            >
              <FileText className="size-4 text-primary" />
              <span>Manage Study Notes</span>
            </Link>
            <button
              type="button"
              onClick={() => {
                setMobileContextOpen(false);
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
        </div>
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

      <Modal
        isOpen={quickSearchOpen}
        onClose={() => setQuickSearchOpen(false)}
        title="Jump to Conversation"
      >
        <div className="space-y-3">
          <div className="relative">
            <Search className="size-4 text-foreground-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <Input
              autoFocus
              type="search"
              placeholder="Search study sessions..."
              value={quickSearchQuery}
              onChange={(e) => setQuickSearchQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  const firstMatch = threads.find((t) =>
                    (t.title || "New Study Session")
                      .toLowerCase()
                      .includes(quickSearchQuery.trim().toLowerCase()),
                  );
                  if (firstMatch) {
                    setThreadId(firstMatch.id);
                    setQuickSearchOpen(false);
                    navigate(`/app/chat/${firstMatch.id}`);
                  }
                }
              }}
              className="pl-9"
            />
          </div>
          <div className="max-h-72 overflow-y-auto space-y-1">
            {threads
              .filter((t) =>
                (t.title || "New Study Session")
                  .toLowerCase()
                  .includes(quickSearchQuery.trim().toLowerCase()),
              )
              .map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setThreadId(t.id);
                    setQuickSearchOpen(false);
                    navigate(`/app/chat/${t.id}`);
                  }}
                  className={cn(
                    "w-full flex items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-xs text-left transition-colors cursor-pointer",
                    t.id === threadId
                      ? "bg-primary text-primary-foreground font-semibold"
                      : "hover:bg-surface-muted text-foreground",
                  )}
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <MessageSquare className="size-3.5 shrink-0 opacity-80" />
                    <span className="truncate">{t.title || "New Study Session"}</span>
                  </span>
                  {t.subject && (
                    <span className="text-[10px] opacity-75 shrink-0">{t.subject}</span>
                  )}
                </button>
              ))}
          </div>
        </div>
      </Modal>
    </div>
  );
};
