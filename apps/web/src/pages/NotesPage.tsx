import React, { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import {
  UploadCloud,
  FileText,
  CheckCircle2,
  Clock,
  Trash2,
  RefreshCw,
  AlertCircle,
  Search,
  ArrowLeft,
  LayoutGrid,
  List as ListIcon,
} from "lucide-react";
import { Card, Badge, Button, Input, EmptyState, Loader } from "../components/ui";
import { StreamingMarkdown } from "../features/tutor/StreamingMarkdown";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { NoteResponse } from "../api/client";

export const NotesPage: React.FC = () => {
  const { noteId } = useParams<{ noteId?: string }>();
  const navigate = useNavigate();
  const { api, isQuotaExhausted } = useAuth();
  const notesQuotaReached = isQuotaExhausted("notes");
  const toast = useToast();

  const [notes, setNotes] = useState<NoteResponse[]>([]);
  const [selectedNote, setSelectedNote] = useState<NoteResponse | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "ready" | "processing" | "failed">(
    "all",
  );
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [notesTotal, setNotesTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const hasProcessingNotes = notes.some(
    (note) => note.status === "pending" || note.status === "processing",
  );

  const fetchNotes = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listNotes({
        limit: 50,
        search: debouncedSearchQuery || undefined,
        status: statusFilter === "all" ? undefined : statusFilter,
      });
      if (res?.items) {
        setNotes(res.items);
        setNotesTotal(res.total ?? res.items.length);
      }
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load your notes right now.");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearchQuery(searchQuery.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    let ignore = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        if (noteId) {
          const single = await api.getNote(noteId);
          if (!ignore) setSelectedNote(single);
        } else {
          setSelectedNote(null);
          const res = await api.listNotes({
            limit: 50,
            search: debouncedSearchQuery || undefined,
            status: statusFilter === "all" ? undefined : statusFilter,
          });
          if (!ignore && res?.items) {
            setNotes(res.items);
            setNotesTotal(res.total ?? res.items.length);
          }
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load study notes.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [api, noteId, toast, debouncedSearchQuery, statusFilter]);

  // Keep the detail view in sync while its document is being processed.
  useEffect(() => {
    if (
      !noteId ||
      !selectedNote ||
      selectedNote.id !== noteId ||
      (selectedNote.status !== "pending" && selectedNote.status !== "processing")
    ) {
      return;
    }

    let cancelled = false;
    let inFlight = false;
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const updated = await api.getNote(noteId);
        if (!cancelled) setSelectedNote(updated);
      } catch {
        // A temporary polling failure should not interrupt the page.
      } finally {
        inFlight = false;
      }
    };

    const intervalId = window.setInterval(() => void poll(), 5000);
    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [api, noteId, selectedNote, selectedNote?.id, selectedNote?.status]);

  // Refresh the registry only while at least one note is still processing.
  useEffect(() => {
    if (noteId || !hasProcessingNotes) return;

    let cancelled = false;
    let inFlight = false;
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const res = await api.listNotes({
          limit: 50,
          search: debouncedSearchQuery || undefined,
          status: statusFilter === "all" ? undefined : statusFilter,
        });
        if (!cancelled && res?.items) {
          setNotes(res.items);
          setNotesTotal(res.total ?? res.items.length);
        }
      } catch {
        // Keep the last known status; the next poll can recover.
      } finally {
        inFlight = false;
      }
    };

    const intervalId = window.setInterval(() => void poll(), 5000);
    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [api, noteId, hasProcessingNotes, debouncedSearchQuery, statusFilter]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || notesQuotaReached) return;

    if (file.size > 10 * 1024 * 1024) {
      const msg = "File exceeds the 10 MB upload limit.";
      setError(msg);
      toast.error(msg);
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    setError(null);

    try {
      await api.uploadNote(file, file.name.replace(/\.[^/.]+$/, ""), setUploadProgress);
      toast.success("Note uploaded and queued for processing.");
      await fetchNotes();
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not upload that document.");
      setError(msg);
      toast.error(msg);
    } finally {
      setUploading(false);
      setUploadProgress(0);
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await api.deleteNote(id);
      setNotes((prev) => prev.filter((n) => n.id !== id));
      toast.success("Note deleted.");
      if (selectedNote?.id === id) {
        navigate("/app/notes");
      }
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not delete that note.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleRetry = async (id: string) => {
    if (notesQuotaReached) return;
    setRetryingId(id);
    setError(null);
    try {
      const updated = await api.retryNote(id);
      setNotes((prev) => prev.map((n) => (n.id === id ? updated : n)));
      if (selectedNote?.id === id) {
        setSelectedNote(updated);
      }
      toast.success("Note reprocessing started.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not retry processing right now.");
      setError(msg);
      toast.error(msg);
    } finally {
      setRetryingId(null);
    }
  };

  const renderStatusBadge = (status: string) => {
    if (status === "ready") {
      return (
        <Badge variant="success">
          <CheckCircle2 className="size-3" />
          <span>Ready</span>
        </Badge>
      );
    }
    if (status === "failed") {
      return (
        <Badge variant="danger">
          <AlertCircle className="size-3" />
          <span>Failed</span>
        </Badge>
      );
    }
    return (
      <Badge variant="warning">
        <Clock className="size-3" />
        <span className="capitalize">{status}</span>
      </Badge>
    );
  };

  // Detail View (/app/notes/:noteId)
  if (noteId) {
    if (loading) {
      return (
        <div className="max-w-4xl mx-auto py-12">
          <Loader text="Loading note details..." />
        </div>
      );
    }

    if (!selectedNote) {
      return (
        <div className="max-w-4xl mx-auto space-y-4">
          <Button variant="outline" size="sm" onClick={() => navigate("/app/notes")}>
            <ArrowLeft className="size-4" />
            <span>Back to Notes</span>
          </Button>
          <EmptyState
            icon={<AlertCircle className="size-6 text-danger" />}
            title="Note not found"
            description={error || "This note could not be found or you do not have access."}
          />
        </div>
      );
    }

    return (
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Button variant="outline" size="sm" onClick={() => navigate("/app/notes")}>
            <ArrowLeft className="size-4" />
            <span>Back to My Notes</span>
          </Button>
          <div className="flex flex-wrap items-center gap-2">
            {selectedNote.status === "failed" && (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => handleRetry(selectedNote.id)}
                disabled={retryingId === selectedNote.id || notesQuotaReached}
              >
                <RefreshCw
                  className={`size-3.5 ${retryingId === selectedNote.id ? "animate-spin" : ""}`}
                />
                <span>Retry Processing</span>
              </Button>
            )}
            <Button variant="danger" size="sm" onClick={() => handleDelete(selectedNote.id)}>
              <Trash2 className="size-3.5" />
              <span>Delete</span>
            </Button>
          </div>
        </div>

        <Card className="space-y-4 p-6">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
            <div>
              <h1 className="text-xl font-bold font-serif text-foreground">{selectedNote.title}</h1>
              <p className="text-xs text-foreground-muted mt-1">
                Uploaded {new Date(selectedNote.created_at).toLocaleString()}
              </p>
            </div>
            {renderStatusBadge(selectedNote.status)}
          </div>

          {selectedNote.status === "failed" ? (
            <div className="rounded-xl border border-danger/30 bg-danger/10 p-4 text-xs text-danger">
              Processing failed for this document. Click "Retry Processing" to re-queue it for
              indexing.
            </div>
          ) : selectedNote.content || selectedNote.summary ? (
            <div className="space-y-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
                Full Note Content
              </h2>
              <StreamingMarkdown
                content={selectedNote.content || selectedNote.summary || ""}
                contentKind="notes"
              />
            </div>
          ) : (
            <p className="text-xs text-foreground-muted">
              This document is currently being indexed. Refresh in a few moments to view its
              summary.
            </p>
          )}
        </Card>
      </div>
    );
  }

  const filteredNotes = notes;

  return (
    <div className="app-page space-y-6 sm:space-y-8">
      <div className="app-page-header flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <p className="app-page-eyebrow">Your study library</p>
          <h1 className="app-page-title text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
            Study Materials &amp; Notes
          </h1>
          <p className="app-page-description text-xs text-foreground-muted mt-0.5">
            Upload class notes, textbooks, or summaries so the AI Tutor can ground answers in your
            materials.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={fetchNotes} disabled={loading}>
          <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </Button>
      </div>

      {notesQuotaReached && (
        <div
          role="alert"
          className="rounded-xl border border-warning/30 bg-warning/10 p-3.5 text-xs text-foreground"
        >
          You have used all your note-processing requests for today. Your notes quota resets at
          midnight EAT.
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Upload Dropzone */}
      <Card className="flex flex-col items-center justify-center border-dashed border-2 border-border py-10 text-center">
        <div className="size-12 rounded-2xl bg-primary/10 text-primary flex items-center justify-center mb-3">
          <UploadCloud className="size-6" />
        </div>
        <h2 className="text-base font-semibold text-foreground">Upload Revision Notes</h2>
        <p className="text-xs text-foreground-muted mt-1 max-w-sm">
          PDF, DOCX, TXT, Markdown, or images (JPEG/PNG/WEBP) up to 10MB.
        </p>
        <label className="mt-4 cursor-pointer">
          <span className="inline-flex items-center justify-center h-10 px-4 text-sm rounded-xl gap-2 bg-primary text-primary-foreground font-semibold hover:opacity-90 transition-opacity">
            {uploading ? `Uploading document ${uploadProgress}%...` : "Select Document"}
          </span>
          <input
            type="file"
            onChange={handleFileUpload}
            disabled={uploading || notesQuotaReached}
            className="hidden"
            accept=".pdf,.docx,.odt,.xlsx,.ods,.csv,.tsv,.txt,.md,.markdown,.jpg,.jpeg,.png,.webp"
          />
          {uploading ? (
            <div className="mt-3 w-full max-w-xs space-y-1" role="status" aria-live="polite">
              <div className="flex justify-between text-xs text-foreground-muted">
                <span>Uploading document</span>
                <span>{uploadProgress}%</span>
              </div>
              <progress
                className="h-2 w-full accent-primary"
                value={uploadProgress}
                max={100}
                aria-label="Note upload progress"
              />
            </div>
          ) : null}
        </label>
      </Card>

      {/* Document Registry */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <h3 className="text-xs font-bold text-foreground-muted tracking-wide uppercase">
            Your Study Files ({notesTotal})
          </h3>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:items-center">
            <div className="relative w-full sm:w-64">
              <Search className="size-3.5 text-foreground-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <Input
                type="search"
                placeholder="Search title or summary..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-8 py-1.5 text-xs"
                aria-label="Search saved study notes by title or summary"
              />
            </div>
            <div className="inline-flex items-center self-start rounded-xl border border-border bg-surface p-1">
              <button
                type="button"
                onClick={() => setViewMode("grid")}
                aria-label="Grid view"
                aria-pressed={viewMode === "grid"}
                className={`rounded-lg p-2 transition-colors ${
                  viewMode === "grid"
                    ? "bg-primary/10 text-primary"
                    : "text-foreground-muted hover:text-foreground"
                }`}
              >
                <LayoutGrid className="size-4" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode("list")}
                aria-label="List view"
                aria-pressed={viewMode === "list"}
                className={`rounded-lg p-2 transition-colors ${
                  viewMode === "list"
                    ? "bg-primary/10 text-primary"
                    : "text-foreground-muted hover:text-foreground"
                }`}
              >
                <ListIcon className="size-4" />
              </button>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-2" aria-label="Filter study notes by processing status">
          {(["all", "ready", "processing", "failed"] as const).map((status) => (
            <button
              key={status}
              type="button"
              onClick={() => setStatusFilter(status)}
              aria-pressed={statusFilter === status}
              className={`min-h-10 rounded-full border px-3 text-xs font-semibold capitalize transition-colors ${statusFilter === status ? "border-primary bg-primary/10 text-primary" : "border-border bg-surface text-foreground-muted hover:text-foreground"}`}
            >
              {status === "all" ? "All files" : status}
            </button>
          ))}
        </div>

        {loading ? (
          <Card className="py-12">
            <Loader text="Loading your study files..." />
          </Card>
        ) : filteredNotes.length === 0 ? (
          <EmptyState
            icon={<FileText className="size-6" />}
            title={searchQuery ? "No matching notes" : "No revision files uploaded yet"}
            description={
              searchQuery || statusFilter !== "all"
                ? "Try a different search term or clear the status filter."
                : "Upload a PDF, Word doc, or markdown summary above to activate study grounding."
            }
          />
        ) : (
          <div
            className={
              viewMode === "grid"
                ? "grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3"
                : "flex min-w-0 flex-col gap-2.5"
            }
          >
            {filteredNotes.map((note) => (
              <Card
                key={note.id}
                className={
                  viewMode === "grid"
                    ? "flex min-w-0 flex-col gap-4 overflow-hidden p-4"
                    : "flex min-w-0 flex-col justify-between gap-3 overflow-hidden p-4 sm:flex-row sm:items-center"
                }
              >
                <button
                  type="button"
                  onClick={() => navigate(`/app/notes/${note.id}`)}
                  className="flex items-start sm:items-center gap-3 text-left w-full sm:w-auto min-w-0 flex-1 overflow-hidden cursor-pointer group"
                >
                  <div className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-surface-muted text-foreground">
                    <FileText className="size-5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <h4 className="text-sm font-semibold text-foreground leading-tight wrap-break-word sm:truncate group-hover:text-primary transition-colors">
                      {note.title}
                    </h4>
                    <p className="mt-1 text-[11px] text-foreground-muted">
                      {note.title.split(".").pop()?.toUpperCase() || "FILE"} · Uploaded{" "}
                      {new Date(note.created_at).toLocaleDateString()}
                    </p>
                    {note.summary ? (
                      <div className="relative mt-2 max-h-16 overflow-hidden">
                        <StreamingMarkdown
                          content={note.summary}
                          contentKind="notes"
                          disableLinks
                          className="text-xs text-foreground-muted [&_p]:mb-1 [&_p]:wrap-break-word [&_h1]:text-xs [&_h2]:text-xs [&_h3]:text-xs [&_h4]:text-xs"
                        />
                        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-5 bg-linear-to-t from-surface to-transparent" />
                      </div>
                    ) : null}
                    <span className="mt-1.5 inline-block text-[11px] font-medium text-primary">
                      Open full note →
                    </span>
                  </div>
                </button>

                <div
                  className={
                    viewMode === "grid"
                      ? "flex flex-wrap items-center gap-2"
                      : "flex shrink-0 items-center gap-2 self-end sm:self-center"
                  }
                >
                  {renderStatusBadge(note.status)}
                  {note.status === "failed" && (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleRetry(note.id)}
                      disabled={retryingId === note.id || notesQuotaReached}
                      aria-label={`Retry processing ${note.title}`}
                    >
                      <RefreshCw
                        className={`size-3.5 ${retryingId === note.id ? "animate-spin" : ""}`}
                      />
                      <span>Retry</span>
                    </Button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleDelete(note.id)}
                    aria-label={`Delete ${note.title}`}
                    className="p-1.5 rounded-lg text-foreground-muted hover:text-danger hover:bg-danger/10 transition-colors cursor-pointer"
                  >
                    <Trash2 className="size-4" />
                  </button>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
