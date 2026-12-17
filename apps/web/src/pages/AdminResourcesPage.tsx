import React, { useCallback, useEffect, useState } from "react";
import { Archive, Download, FileText, LoaderCircle, RefreshCw, Upload } from "lucide-react";
import type { LearningResource, ResourceSourceMetadata, ResourceUploadPayload } from "../api/client";
import { useAuth } from "../context/useAuth";
import { getFriendlyErrorMessage } from "../lib/errors";

const types = ["notes", "past_paper", "marking_scheme", "revision", "textbook", "worksheet", "other"];
const sourceMetadataFields: { key: keyof ResourceSourceMetadata; label: string; placeholder: string }[] = [
  { key: "jurisdiction", label: "Jurisdiction / authority", placeholder: "Kenya" },
  { key: "awarding_body", label: "Awarding / examination body", placeholder: "KNEC, Cambridge, university..." },
  { key: "qualification", label: "Qualification / programme", placeholder: "KCSE, Diploma in..." },
  { key: "pathway", label: "Pathway / trade / discipline", placeholder: "STEM, Electrical Installation..." },
  { key: "assessment_type", label: "Assessment type", placeholder: "Theory paper, practical, CAT..." },
  { key: "learning_outcome", label: "Learning outcome", placeholder: "What should the learner be able to do?" },
  { key: "syllabus_edition", label: "Syllabus / specification edition", placeholder: "2025–2026 syllabus" },
  { key: "effective_date", label: "Effective date", placeholder: "YYYY-MM-DD" },
  { key: "source_url", label: "Original source URL (HTTPS)", placeholder: "https://..." },
];

const field = "w-full rounded-xl border border-border bg-background px-3 py-2.5 text-sm text-foreground";
const label = "mb-1.5 block text-xs font-semibold text-foreground-muted";

function bytes(value: number) {
  return value < 1048576 ? `${Math.round(value / 1024)} KB` : `${(value / 1048576).toFixed(1)} MB`;
}

export const AdminResourcesPage: React.FC = () => {
  const { api } = useAuth();
  const [items, setItems] = useState<LearningResource[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [curriculum, setCurriculum] = useState("CBC");
  const [subject, setSubject] = useState("");
  const [topic, setTopic] = useState("");
  const [moduleName, setModuleName] = useState("");
  const [level, setLevel] = useState("Grade 1");
  const [type, setType] = useState("notes");
  const [year, setYear] = useState("");
  const [description, setDescription] = useState("");
  const [license, setLicense] = useState("");
  const [licenseUrl, setLicenseUrl] = useState("");
  const [attribution, setAttribution] = useState("");
  const [redistributable, setRedistributable] = useState(false);
  const [sourceMetadata, setSourceMetadata] = useState<ResourceSourceMetadata>({});

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await api.listAdminResources({ limit: 100, offset: 0 });
      setItems(result.items);
      setTotal(result.total);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load resources."));
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    let active = true;
    api.listAdminResources({ limit: 100, offset: 0 })
      .then(result => {
        if (active) {
          setItems(result.items);
          setTotal(result.total);
        }
      })
      .catch(err => {
        if (active) setError(getFriendlyErrorMessage(err, "Could not load resources."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [api]);

  const upload = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!file || !title.trim() || !subject.trim()) {
      setError("Choose a file and enter its title and subject.");
      return;
    }
    if (redistributable && (!license.trim() || !attribution.trim())) {
      setError("Public redistribution requires a licence and source attribution.");
      return;
    }
    const payload: ResourceUploadPayload = {
      file,
      title: title.trim(),
      curriculum: curriculum.trim(),
      subject: subject.trim(),
      topic: topic.trim() || undefined,
      module: moduleName.trim() || undefined,
      level: level.trim(),
      resource_type: type,
      description: description.trim() || undefined,
      academic_year: year ? Number(year) : undefined,
      language: "en",
      access_type: redistributable ? "public" : "restricted",
      license_name: license.trim() || undefined,
      license_url: licenseUrl.trim() || undefined,
      source_attribution: attribution.trim() || undefined,
      source_metadata: Object.fromEntries(
        Object.entries(sourceMetadata).filter(([, value]) => value?.trim()),
      ),
      redistribution_allowed: redistributable,
    };
    setUploading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.uploadAdminResource(payload);
      setSuccess(`“${result.title}” uploaded as a draft.`);
      setFile(null);
      setTitle("");
      setSubject("");
      setTopic("");
      setModuleName("");
      setLevel("Grade 1");
      setType("notes");
      setYear("");
      setDescription("");
      setLicense("");
      setLicenseUrl("");
      setAttribution("");
      setSourceMetadata({});
      setRedistributable(false);
      await refresh();
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Upload failed."));
    } finally {
      setUploading(false);
    }
  };

  const publish = async (item: LearningResource) => {
    setBusy(item.id);
    setError("");
    try {
      await api.updateAdminResource(item.id, { publication_status: "published", access_type: item.redistribution_allowed ? "public" : "restricted" });
      setSuccess(`“${item.title}” is published for signed-in learners.`);
      await refresh();
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not publish this resource."));
    } finally {
      setBusy(null);
    }
  };

  const edit = async (item: LearningResource) => {
    const nextTitle = window.prompt("Resource title", item.title);
    if (nextTitle === null || !nextTitle.trim()) return;
    const nextSubject = window.prompt("Subject", item.subject);
    if (nextSubject === null || !nextSubject.trim()) return;
    const nextTopic = window.prompt("Topic (leave blank to clear)", item.topic ?? "");
    if (nextTopic === null) return;
    const nextModule = window.prompt("Module / unit (leave blank to clear)", item.module ?? "");
    if (nextModule === null) return;
    const nextDescription = window.prompt("Description (leave blank to clear)", item.description ?? "");
    if (nextDescription === null) return;
    setBusy(item.id);
    setError("");
    setSuccess("");
    try {
      await api.updateAdminResource(item.id, {
        title: nextTitle.trim(),
        subject: nextSubject.trim(),
        topic: nextTopic.trim() || null,
        module: nextModule.trim() || null,
        description: nextDescription.trim() || null,
      });
      setSuccess(`“${nextTitle.trim()}” updated.`);
      await refresh();
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not update this resource."));
    } finally {
      setBusy(null);
    }
  };

  const archive = async (item: LearningResource) => {
    if (!window.confirm(`Archive “${item.title}”?`)) return;
    setBusy(item.id);
    setError("");
    try {
      await api.archiveAdminResource(item.id);
      setSuccess(`“${item.title}” archived.`);
      await refresh();
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not archive this resource."));
    } finally {
      setBusy(null);
    }
  };

  const download = async (item: LearningResource) => {
    setBusy(item.id);
    setError("");
    try {
      const result = await api.getResourceDownloadUrl(item.id);
      window.open(result.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not prepare download."));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-5">
        <div>
          <h1 className="flex items-center gap-2 font-serif text-xl font-bold text-foreground sm:text-2xl">
            <FileText className="size-5 text-primary" /> Learning resources
          </h1>
          <p className="mt-1 text-xs text-foreground-muted">Upload, publish and archive downloadable study materials.</p>
        </div>
        <button onClick={() => void refresh()} disabled={loading} className="inline-flex items-center gap-2 rounded-xl border border-border px-3 py-2 text-xs font-semibold">
          <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </header>

      {error && <p role="alert" className="rounded-xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</p>}
      {success && <p role="status" className="rounded-xl border border-success/30 bg-success/10 px-4 py-3 text-sm text-success">{success}</p>}

      <section className="rounded-2xl border border-border bg-surface p-4 sm:p-6">
        <h2 className="mb-5 font-semibold text-foreground">Upload a resource</h2>
        <form onSubmit={upload} className="grid gap-4 md:grid-cols-2">
          <label><span className={label}>Title *</span><input className={field} value={title} onChange={e => setTitle(e.target.value)} required maxLength={255} /></label>
          <label><span className={label}>Subject *</span><input className={field} value={subject} onChange={e => setSubject(e.target.value)} required maxLength={64} placeholder="Mathematics" /></label>
          <label><span className={label}>Topic (optional)</span><input className={field} value={topic} onChange={e => setTopic(e.target.value)} maxLength={120} placeholder="Fractions" /></label>
          <label><span className={label}>Module / unit (optional)</span><input className={field} value={moduleName} onChange={e => setModuleName(e.target.value)} maxLength={120} placeholder="Module 1" /></label>
          <label><span className={label}>Curriculum *</span><input className={field} value={curriculum} onChange={e => setCurriculum(e.target.value)} required maxLength={32} /></label>
          <label><span className={label}>Grade / level</span><input className={field} value={level} onChange={e => setLevel(e.target.value)} maxLength={32} /></label>
          <label><span className={label}>Resource type</span><select className={field} value={type} onChange={e => setType(e.target.value)}>{types.map(t => <option key={t} value={t}>{t.replaceAll("_", " ")}</option>)}</select></label>
          <label><span className={label}>Academic year</span><input className={field} type="number" min="1900" max="2200" value={year} onChange={e => setYear(e.target.value)} /></label>
          <label className="md:col-span-2"><span className={label}>File (PDF, DOCX, TXT or MD; max 20 MB) *</span><input className={field} type="file" accept=".pdf,.docx,.txt,.md" onChange={e => setFile(e.target.files?.[0] ?? null)} required /></label>
          <label className="md:col-span-2"><span className={label}>Description</span><textarea className={field} rows={2} value={description} onChange={e => setDescription(e.target.value)} /></label>
          <fieldset className="md:col-span-2 rounded-xl border border-border p-4">
            <legend className="px-1 text-sm font-semibold text-foreground">Curriculum and qualification provenance</legend>
            <p className="mb-3 text-xs text-foreground-muted">Add the awarding body, qualification and assessment context. These details help GilaniAI select and cite the correct learning material.</p>
            <div className="grid gap-3 md:grid-cols-2">
              <label>
                <span className={label}>Source authority class</span>
                <select
                  className={field}
                  value={sourceMetadata.source_class ?? ""}
                  onChange={event =>
                    setSourceMetadata(current => ({
                      ...current,
                      source_class: event.target.value as ResourceSourceMetadata["source_class"],
                    }))
                  }
                >
                  <option value="">Choose source class</option>
                  <option value="official_curriculum">Official curriculum / examination authority</option>
                  <option value="approved_learning_resource">Approved learning resource</option>
                  <option value="academic_source">Academic / scholarly source</option>
                </select>
              </label>
              {sourceMetadataFields.map(item => (
                <label key={item.key}>
                  <span className={label}>{item.label}</span>
                  <input
                    className={field}
                    value={sourceMetadata[item.key] ?? ""}
                    onChange={event =>
                      setSourceMetadata(current => ({
                        ...current,
                        [item.key]: event.target.value,
                      }))
                    }
                    placeholder={item.placeholder}
                    maxLength={item.key === "learning_outcome" ? 500 : 160}
                  />
                </label>
              ))}
            </div>
          </fieldset>
          <div className="md:col-span-2 space-y-3 rounded-xl border border-border p-4">
            <label className="flex items-start gap-2 text-sm text-foreground">
              <input type="checkbox" className="mt-0.5 accent-primary" checked={redistributable} onChange={e => setRedistributable(e.target.checked)} />
              <span>We have permission to redistribute this resource publicly.<span className="block text-xs text-foreground-muted">Leave unchecked for signed-in learner access only.</span></span>
            </label>
            {redistributable && <div className="grid gap-3 md:grid-cols-2">
              <label><span className={label}>Licence / permission basis *</span><input className={field} value={license} onChange={e => setLicense(e.target.value)} required maxLength={120} /></label>
              <label><span className={label}>Licence URL</span><input className={field} type="url" value={licenseUrl} onChange={e => setLicenseUrl(e.target.value)} maxLength={1024} /></label>
              <label className="md:col-span-2"><span className={label}>Source attribution *</span><input className={field} value={attribution} onChange={e => setAttribution(e.target.value)} required /></label>
            </div>}
          </div>
          <div className="md:col-span-2 flex justify-end">
            <button disabled={uploading} className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground disabled:opacity-60">
              {uploading ? <LoaderCircle className="size-4 animate-spin" /> : <Upload className="size-4" />}
              {uploading ? "Uploading..." : "Upload as draft"}
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-2xl border border-border bg-surface p-4 sm:p-6">
        <div className="mb-4 flex items-center justify-between"><h2 className="font-semibold text-foreground">Uploaded resources</h2><span className="text-xs text-foreground-muted">{total} total</span></div>
        {loading ? <div className="flex justify-center py-10"><LoaderCircle className="size-5 animate-spin" /></div> : items.length === 0 ? <p className="py-10 text-center text-sm text-foreground-muted">No resources uploaded yet.</p> : (
          <div className="divide-y divide-border">
            {items.map(item => <article key={item.id} className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0"><h3 className="truncate text-sm font-semibold text-foreground">{item.title}</h3><p className="mt-1 text-xs text-foreground-muted">{item.curriculum} · {item.subject} · {item.level ?? "Level not set"} · {item.topic ?? "General"} · {item.module ?? "No module"} · {item.resource_type.replaceAll("_", " ")}</p><p className="mt-1 text-[11px] text-foreground-muted">{item.file_name} · {bytes(item.file_size_bytes)}</p></div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-border px-2.5 py-1 text-[11px] font-semibold capitalize text-foreground-muted">{item.publication_status}</span>
                <button onClick={() => void download(item)} disabled={busy === item.id} className="inline-flex items-center gap-1 rounded-lg border border-border px-3 py-2 text-xs"><Download className="size-3.5" /> File</button>
                <button onClick={() => void edit(item)} disabled={busy === item.id} className="rounded-lg border border-border px-3 py-2 text-xs font-semibold">Edit</button>
                {item.publication_status === "draft" && <button onClick={() => void publish(item)} disabled={busy === item.id} className="rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground">{busy === item.id ? "Working..." : "Publish"}</button>}
                {item.publication_status !== "archived" && <button onClick={() => void archive(item)} disabled={busy === item.id} className="inline-flex items-center gap-1 rounded-lg border border-border px-3 py-2 text-xs"><Archive className="size-3.5" /> Archive</button>}
              </div>
            </article>)}
          </div>
        )}
      </section>
    </div>
  );
};

export default AdminResourcesPage;
