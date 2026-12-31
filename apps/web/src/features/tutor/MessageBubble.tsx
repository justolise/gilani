import React, { useEffect, useState } from "react";
import {
  Check,
  ChevronDown,
  Copy,
  Share2,
  FileText,
  GraduationCap,
  Pencil,
  RotateCcw,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { StreamingMarkdown } from "./StreamingMarkdown";
import { useToast } from "../../context/toast-context-def";
import { useAuth } from "../../context/useAuth";
import { cn } from "../../components/ui/cn";
import type { BillingEstimate, CitationAudit, CitationSource } from "../../api/client";

function formatAttachmentSize(bytes?: number): string {
  if (!bytes || !Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${Math.round(bytes)} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const CollapsibleSourcesChip: React.FC<{
  citations: CitationSource[];
  citationAudit?: CitationAudit;
  citationAuditText: string | null;
}> = ({ citations, citationAudit, citationAuditText }) => {
  const [open, setOpen] = useState(false);
  const count = citations.length;
  return (
    <section aria-label="Sources and references" className="w-full">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-muted/60 px-3 py-1 text-xs font-medium text-foreground-muted hover:bg-surface-muted hover:text-foreground transition-colors cursor-pointer"
      >
        <FileText className="size-3.5 text-primary" />
        <span>
          {count > 0
            ? `${count} ${count === 1 ? "source" : "sources"} · References`
            : "Sources & references"}
        </span>
        <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} />
      </button>
      {open ? (
        <div className="mt-2 w-full rounded-xl border border-border bg-surface-muted/40 p-3">
          <ul className="space-y-2">
            {citations.map((source, index) => {
              const rawUrl = source.url ?? source.source_url;
              const safeUrl = rawUrl && /^https?:\/\//i.test(rawUrl) ? rawUrl : undefined;
              const sourceType = source.sourceType ?? source.source_type;
              const sourceId = source.id ?? source.citation_id ?? `S${index + 1}`;
              const pages = source.pageNumbers ?? source.page_numbers ?? [];
              const resourceType = source.resourceType ?? source.resource_type;
              const sourceClass = source.sourceClass ?? source.source_class;
              const academicYear = source.academicYear ?? source.academic_year;
              const attribution = source.attribution ?? source.source_attribution;
              const license = source.license ?? source.license_name;
              return (
                <li key={sourceId} className="text-xs text-foreground-muted">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px]">
                      [{sourceId}]
                    </span>
                    {safeUrl ? (
                      <a
                        href={safeUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-medium text-primary underline-offset-2 hover:underline"
                      >
                        {source.title}
                      </a>
                    ) : (
                      <span className="font-medium text-foreground">{source.title}</span>
                    )}
                    <span className="rounded-full border border-border px-1.5 py-0.5 text-[10px]">
                      {sourceType === "private_note"
                        ? "Your note"
                        : sourceClass || sourceType || "Reference"}
                    </span>
                  </div>
                  <p className="mt-1 pl-1.5">
                    {[
                      source.curriculum,
                      source.subject,
                      source.level,
                      resourceType,
                      academicYear,
                      source.jurisdiction,
                      source.awardingBody,
                      source.qualification,
                      source.pathway,
                      source.assessmentType,
                      source.learningOutcome,
                      source.syllabusEdition,
                      source.effectiveDate,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    {pages.length > 0 ? ` · p. ${pages.join(", ")}` : ""}
                    {attribution ? ` · ${attribution}` : ""}
                    {license ? ` · ${license}` : ""}
                  </p>
                </li>
              );
            })}
          </ul>
          {citationAuditText && (
            <p
              aria-live="polite"
              className={cn(
                "mt-2 border-t border-border pt-2 text-[11px]",
                citationAudit?.has_unknown_ids ? "text-warning" : "text-foreground-muted",
              )}
            >
              {citationAuditText}
            </p>
          )}
        </div>
      ) : null}
    </section>
  );
};

export interface MessageAttachment {
  fileId?: string;
  filename: string;
  url: string;
  contentType?: string;
  previewUrl?: string;
  sizeBytes?: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  feedback?: "up" | "down" | null;
  attachment?: MessageAttachment;
  attachments?: MessageAttachment[];
  citations?: CitationSource[];
  citationAudit?: CitationAudit;
  billingEstimate?: BillingEstimate;
}

const MessageAttachmentPreview: React.FC<{ attachment: MessageAttachment }> = ({ attachment }) => {
  const { api } = useAuth();
  const [url, setUrl] = useState(attachment.url);

  useEffect(() => {
    let active = true;
    if (!attachment.fileId)
      return () => {
        active = false;
      };
    void api
      .renewChatAttachmentUrl(attachment.fileId)
      .then((response) => {
        if (active) setUrl(response.url);
      })
      .catch(() => {
        // Keep the last known URL if renewal is temporarily unavailable.
      });
    return () => {
      active = false;
    };
  }, [api, attachment.fileId, attachment.url]);

  const isImage =
    attachment.contentType?.startsWith("image/") ||
    /\.(png|jpe?g|gif|webp)$/i.test(attachment.filename);

  if (isImage) {
    return (
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="group relative block overflow-hidden rounded-xl border border-white/20 bg-black/15 shadow-xs"
      >
        <img
          src={attachment.previewUrl || url}
          alt={attachment.filename}
          className="max-h-64 w-auto max-w-full object-contain transition-transform duration-200 group-hover:scale-[1.01]"
        />
        <span className="block truncate bg-black/35 px-2.5 py-1 text-[10px] font-medium text-white/90">
          {[attachment.filename, formatAttachmentSize(attachment.sizeBytes)]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </a>
    );
  }

  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-2.5 rounded-xl border border-white/20 bg-white/10 px-3 py-2 text-xs text-primary-foreground hover:bg-white/15 transition-colors max-w-full"
    >
      <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-white/15">
        <FileText className="size-4" />
      </div>
      <div className="min-w-0">
        <p className="truncate font-semibold">{attachment.filename}</p>
        <p className="text-[10px] uppercase tracking-wider opacity-80">
          {[
            attachment.filename.split(".").pop() || "Document",
            formatAttachmentSize(attachment.sizeBytes),
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
    </a>
  );
};

interface MessageBubbleProps {
  message: Message;
  isStreaming?: boolean;
  isLastAssistant?: boolean;
  disabledActions?: boolean;
  disabledAiActions?: boolean;
  onFeedback?: (messageId: string, vote: "up" | "down") => void;
  onRetry?: () => void;
  onEscalate?: () => void;
  onEditUserMessage?: (messageId: string, newContent: string) => void;
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to execCommand fallback
  }

  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(textarea);
    return ok;
  } catch {
    return false;
  }
}

export const MessageBubble: React.FC<MessageBubbleProps> = ({
  message,
  isStreaming = false,
  isLastAssistant = false,
  disabledActions = false,
  disabledAiActions = false,
  onFeedback,
  onRetry,
  onEscalate,
  onEditUserMessage,
}) => {
  const isUser = message.role === "user";
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(message.content);

  const handleCopy = async () => {
    if (!message.content) return;
    const ok = await copyTextToClipboard(message.content);
    if (ok) {
      setCopied(true);
      toast.success(isUser ? "Message copied to clipboard." : "Response copied to clipboard.");
      window.setTimeout(() => setCopied(false), 1800);
    } else {
      toast.error("Could not copy to clipboard.");
    }
  };

  const handleStartEdit = () => {
    setDraft(message.content);
    setEditing(true);
  };

  const handleCancelEdit = () => {
    setDraft(message.content);
    setEditing(false);
  };

  const handleSaveEdit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = draft.trim();
    if (!trimmed) return;
    setEditing(false);
    if (trimmed !== message.content) {
      onEditUserMessage?.(message.id, trimmed);
    } else {
      toast.info("No changes made to your message.");
    }
  };

  if (isUser) {
    return (
      <div className="flex flex-col items-end gap-1.5 w-full max-w-full min-w-0 ml-auto sm:max-w-2xl group">
        {editing ? (
          <form
            onSubmit={handleSaveEdit}
            className="w-full rounded-2xl border border-border bg-surface p-3 shadow-xs space-y-2.5"
          >
            <textarea
              rows={3}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="w-full rounded-xl border border-border bg-background px-3 py-2 text-sm text-foreground placeholder:text-foreground-muted focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary resize-y"
              autoFocus
            />
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={handleCancelEdit}
                className="app-touch-target inline-flex size-11 items-center justify-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-foreground-muted hover:text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
              >
                <X className="size-3.5" />
                <span>Cancel</span>
              </button>
              <button
                type="submit"
                disabled={!draft.trim() || disabledActions}
                className="inline-flex items-center gap-1 rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50 transition-opacity cursor-pointer"
              >
                <Check className="size-3.5" />
                <span>Save &amp; Resend</span>
              </button>
            </div>
          </form>
        ) : (
          <>
            <div className="min-w-0 max-w-full overflow-hidden rounded-2xl rounded-tr-xs bg-primary text-primary-foreground px-3.5 sm:px-4 py-3 shadow-xs text-sm leading-relaxed whitespace-pre-wrap wrap-break-word space-y-2.5">
              {(message.attachments ?? (message.attachment ? [message.attachment] : [])).map(
                (attachment) => (
                  <MessageAttachmentPreview
                    key={attachment.fileId || attachment.url}
                    attachment={attachment}
                  />
                ),
              )}
              {message.content && <div>{message.content}</div>}
            </div>
            <div className="flex items-center gap-1 px-1">
              <button
                type="button"
                onClick={handleCopy}
                aria-label="Copy message"
                title="Copy message"
                className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
              >
                {copied ? (
                  <Check className="size-3.5 text-success" />
                ) : (
                  <Copy className="size-3.5" />
                )}
              </button>
              {onEditUserMessage && (
                <button
                  type="button"
                  onClick={handleStartEdit}
                  disabled={disabledActions || disabledAiActions}
                  aria-label="Edit message"
                  title="Edit message"
                  className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted disabled:opacity-40 transition-colors cursor-pointer"
                >
                  <Pencil className="size-3.5" />
                </button>
              )}
            </div>
          </>
        )}
      </div>
    );
  }

  const showAssistantActions = isLastAssistant && !isStreaming && message.content.trim().length > 0;
  const citationAudit = message.citationAudit;
  const hasCitationSection = Boolean(
    message.citations?.length || citationAudit?.unknown_ids.length,
  );
  let citationAuditText: string | null = null;
  if (citationAudit) {
    if (citationAudit.has_unknown_ids) {
      citationAuditText = `Unmatched citation IDs: ${citationAudit.unknown_ids.join(", ")}. They do not resolve to sources retrieved for this answer.`;
    } else if (citationAudit.cited_ids.length > 0) {
      citationAuditText =
        "Inline citation IDs match retrieved sources. This checks source identity, not whether each source fully supports its claim.";
    } else if (citationAudit.available_ids.length > 0) {
      citationAuditText =
        "Sources were retrieved, but no inline citation IDs were used in this answer.";
    }
  }

  return (
    <div className="flex flex-col items-start gap-2 w-full max-w-full min-w-0 mr-auto sm:max-w-4xl">
      <div className="w-full min-w-0 max-w-full overflow-hidden bg-transparent border-0 shadow-none px-0 py-1 text-foreground wrap-break-word">
        {message.billingEstimate ? (
          <div className="mb-2 rounded-xl border border-primary/20 bg-primary/5 px-3 py-2 text-xs">
            <p className="font-semibold text-primary">
              Estimated credit hold: {message.billingEstimate.estimatedCredits.toLocaleString()} credits
            </p>
            <p className="mt-1 text-foreground-muted">
              {message.billingEstimate.includedCredits.toLocaleString()} from monthly allowance ·{" "}
              {message.billingEstimate.purchasedCredits.toLocaleString()} from purchased credits.
            </p>
            <p className="mt-1 text-foreground-muted">
              Temporary reservation. Final charge uses measured AI usage; unused credits are released.
            </p>
          </div>
        ) : null}
        <StreamingMarkdown content={message.content} isStreaming={isStreaming} />
      </div>

      {hasCitationSection ? (
        <CollapsibleSourcesChip
          citations={message.citations ?? []}
          citationAudit={citationAudit}
          citationAuditText={citationAuditText}
        />
      ) : null}

      {showAssistantActions && (
        <div className="flex flex-wrap items-center gap-1 pt-0.5">
          {onFeedback && (
            <>
              <button
                type="button"
                onClick={() => onFeedback(message.id, "up")}
                disabled={disabledActions}
                aria-label="Helpful response"
                aria-pressed={message.feedback === "up"}
                title="Helpful"
                className={cn(
                  "app-touch-target inline-flex size-11 items-center justify-center gap-1 rounded-lg text-xs transition-colors cursor-pointer disabled:opacity-40",
                  message.feedback === "up"
                    ? "bg-success/15 text-success font-medium"
                    : "text-foreground-muted hover:text-foreground hover:bg-surface-muted",
                )}
              >
                <ThumbsUp className="size-3.5" />
              </button>
              <button
                type="button"
                onClick={() => onFeedback(message.id, "down")}
                disabled={disabledActions}
                aria-label="Not helpful response"
                aria-pressed={message.feedback === "down"}
                title="Needs improvement"
                className={cn(
                  "inline-flex items-center gap-1 rounded-lg p-1.5 text-xs transition-colors cursor-pointer disabled:opacity-40",
                  message.feedback === "down"
                    ? "bg-danger/15 text-danger font-medium"
                    : "text-foreground-muted hover:text-foreground hover:bg-surface-muted",
                )}
              >
                <ThumbsDown className="size-3.5" />
              </button>
            </>
          )}

          <button
            type="button"
            onClick={handleCopy}
            aria-label="Copy response"
            title="Copy response"
            className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
          >
            {copied ? <Check className="size-3.5 text-success" /> : <Copy className="size-3.5" />}
          </button>

          <button
            type="button"
            onClick={async () => {
              const shareText = `${message.content}\n\n— Shared from GilaniAI (https://gilaniai.site)`;
              if (navigator.share) {
                try {
                  await navigator.share({ title: "GilaniAI Study Note", text: shareText });
                  return;
                } catch {
                  // Fall back to clipboard if user cancels or share fails
                }
              }
              await navigator.clipboard.writeText(shareText);
            }}
            aria-label="Share response"
            title="Share study note"
            className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
          >
            <Share2 className="size-3.5" />
          </button>

          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              disabled={disabledActions || disabledAiActions}
              aria-label="Retry response"
              title="Regenerate response"
              className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted disabled:opacity-40 transition-colors cursor-pointer"
            >
              <RotateCcw className="size-3.5" />
            </button>
          )}

          {onEscalate && (
            <button
              type="button"
              onClick={onEscalate}
              disabled={disabledActions}
              aria-label="Escalate to teacher"
              title="Escalate to teacher"
              className="app-touch-target inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-foreground hover:bg-surface-muted disabled:opacity-40 transition-colors cursor-pointer"
            >
              <GraduationCap className="size-3.5" />
            </button>
          )}
        </div>
      )}
    </div>
  );
};
