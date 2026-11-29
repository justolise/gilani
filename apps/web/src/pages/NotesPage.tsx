import React, { useState, useEffect } from "react";
import { useAuth } from "../context/useAuth";
import { UploadCloud, FileText, CheckCircle2, Clock, Trash2 } from "lucide-react";
import { Card, Badge } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ENV } from "../config/env";

interface NoteDocument {
  id: string;
  title: string;
  file_name: string;
  status: "pending" | "processing" | "ready" | "failed";
  created_at: string;
}

export const NotesPage: React.FC = () => {
  const { api, token } = useAuth();
  const [notes, setNotes] = useState<NoteDocument[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await api.listNotes();
        if (!ignore && res && res.items) {
          setNotes(res.items as unknown as NoteDocument[]);
        }
      } catch (err: unknown) {
        console.error("Failed to fetch notes", err);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [api]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size > 10 * 1024 * 1024) {
      setError("File exceeds maximum allowed size of 10MB");
      return;
    }

    setUploading(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("title", file.name.replace(/\.[^/.]+$/, ""));

      const resp = await fetch(`${ENV.API_BASE_URL}/v1/notes/upload`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      if (!resp.ok) {
        throw new Error(`Upload failed with HTTP ${resp.status}`);
      }

      const refreshed = await api.listNotes();
      if (refreshed && refreshed.items) {
        setNotes(refreshed.items as unknown as NoteDocument[]);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await fetch(`${ENV.API_BASE_URL}/v1/notes/${id}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      setNotes((prev) => prev.filter((n) => n.id !== id));
    } catch (err) {
      console.error("Failed to delete note", err);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold font-serif tracking-tight text-foreground">
          Study Materials & RAG Knowledge Base
        </h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          Upload class notes, textbooks, or summaries. GilaniAI will ground its tutoring on your
          documents.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-destructive bg-(--destructive)/10 p-3.5 text-xs text-destructive">
          {error}
        </div>
      )}

      {/* Upload Dropzone */}
      <Card className="flex flex-col items-center justify-center border-dashed border-2 border-border py-10 text-center">
        <div className="size-12 rounded-2xl bg-(--primary)/10 text-primary flex items-center justify-center mb-3">
          <UploadCloud className="size-6" />
        </div>
        <h3 className="text-base font-semibold text-foreground">Upload Revision Notes</h3>
        <p className="text-xs text-muted-foreground mt-1 max-w-sm">
          PDF, Word, or Markdown up to 10MB. Files are semantically chunked and indexed into
          pgvector.
        </p>
        <label className="mt-4">
          <Button type="button" disabled={uploading} className="pointer-events-none">
            {uploading ? "Ingesting & Chunking..." : "Select Document"}
          </Button>
          <input
            type="file"
            onChange={handleFileUpload}
            disabled={uploading}
            className="hidden"
            accept=".pdf,.docx,.txt,.md"
          />
        </label>
      </Card>

      {/* Document Registry */}
      <div className="space-y-3">
        <h3 className="text-xs font-bold text-muted-foreground tracking-wide uppercase">
          Your Study Files
        </h3>
        {notes.length === 0 ? (
          <div className="text-center py-10 text-muted-foreground text-xs">
            No revision files uploaded yet. Add a file above to activate RAG grounding.
          </div>
        ) : (
          <div className="grid gap-2.5">
            {notes.map((note) => (
              <Card key={note.id} className="flex items-center justify-between p-4">
                <div className="flex items-center gap-3">
                  <div className="size-10 rounded-xl bg-secondary flex items-center justify-center text-foreground">
                    <FileText className="size-5" />
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-foreground leading-tight">
                      {note.title}
                    </h4>
                    <p className="text-xs text-muted-foreground mt-0.5">{note.file_name}</p>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <Badge variant={note.status === "ready" ? "success" : "warning"}>
                    {note.status === "ready" ? (
                      <CheckCircle2 className="size-3" />
                    ) : (
                      <Clock className="size-3" />
                    )}
                    <span className="capitalize">{note.status}</span>
                  </Badge>
                  <button
                    onClick={() => handleDelete(note.id)}
                    className="p-1.5 text-muted-foreground hover:text-destructive transition-colors cursor-pointer"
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
