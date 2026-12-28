import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Clock3, GraduationCap, Loader2, Send } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type {
  TeacherApplication,
  TeacherApplicationType,
  TeacherSchoolOption,
} from "../api/client";

const OPEN_STATUSES = new Set(["pending", "needs_information"]);

function splitItems(value: string): string[] {
  return [...new Set(value.split(",").map((item) => item.trim()).filter(Boolean))];
}

function statusVariant(status: string): "success" | "warning" | "danger" | "info" {
  if (status === "approved" || status === "verified") return "success";
  if (status === "rejected" || status === "suspended") return "danger";
  if (status === "needs_information" || status === "pending") return "warning";
  return "info";
}

export const TeacherApplicationPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [application, setApplication] = useState<TeacherApplication | null>(null);
  const [teacherProfile, setTeacherProfile] = useState<{
    application_type: TeacherApplicationType;
    school_id?: string | null;
    subjects: string[];
    qualifications: string[];
    years_experience: number;
    professional_bio: string;
    verification_status: string;
  } | null>(null);
  const [schools, setSchools] = useState<TeacherSchoolOption[]>([]);
  const [applicationType, setApplicationType] = useState<TeacherApplicationType>("independent");
  const [schoolId, setSchoolId] = useState("");
  const [schoolName, setSchoolName] = useState("");
  const [schoolEmail, setSchoolEmail] = useState("");
  const [schoolWebsite, setSchoolWebsite] = useState("");
  const [subjects, setSubjects] = useState("");
  const [qualifications, setQualifications] = useState("");
  const [yearsExperience, setYearsExperience] = useState("0");
  const [professionalBio, setProfessionalBio] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isOpen = Boolean(application && OPEN_STATUSES.has(application.status));
  const isEditing = isOpen;
  const isApproved = application?.status === "approved" || teacherProfile?.verification_status === "verified";

  const load = useCallback(async () => {
    const [status, schoolList] = await Promise.all([
      api.getTeacherApplicationStatus(),
      api.listTeacherSchools(),
    ]);
    return { status, schoolList };
  }, [api]);

  const applyLoadedData = useCallback(
    (result: Awaited<ReturnType<typeof load>>) => {
      const current = result.status.application ?? null;
      const profile = result.status.teacher_profile ?? null;
      setApplication(current);
      setTeacherProfile(profile);
      setSchools(result.schoolList.items ?? []);
      const source = current ?? profile;
      if (source) {
        setApplicationType(source.application_type);
        setSchoolId(source.school_id ?? "");
        setSubjects(source.subjects.join(", "));
        setQualifications(source.qualifications.join(", "));
        setYearsExperience(String(source.years_experience));
        setProfessionalBio(source.professional_bio);
      }
    },
    [],
  );

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      applyLoadedData(await load());
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load teacher application details."));
    } finally {
      setLoading(false);
    }
  }, [applyLoadedData, load]);

  useEffect(() => {
    let active = true;
    void load()
      .then((result) => {
        if (!active) return;
        applyLoadedData(result);
        setError(null);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(getFriendlyErrorMessage(err, "Could not load teacher application details."));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [applyLoadedData, load]);

  const selectedSchool = useMemo(
    () => schools.find((school) => school.id === schoolId) ?? null,
    [schools, schoolId],
  );

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    const subjectItems = splitItems(subjects);
    const qualificationItems = splitItems(qualifications);
    const experience = Number(yearsExperience);

    if (subjectItems.length === 0 || qualificationItems.length === 0) {
      setError("Enter at least one subject and one qualification.");
      return;
    }
    if (!Number.isInteger(experience) || experience < 0 || experience > 60) {
      setError("Enter years of experience from 0 to 60.");
      return;
    }
    if (professionalBio.trim().length < 30) {
      setError("Your professional summary must contain at least 30 characters.");
      return;
    }
    if (applicationType === "school" && !isEditing && !schoolId) {
      if (schoolName.trim().length < 2 || !schoolEmail.trim()) {
        setError("Select a verified school or provide the new school's name and contact email.");
        return;
      }
    }

    setSaving(true);
    try {
      if (isEditing && application) {
        await api.updateTeacherApplication(application.id, {
          subjects: subjectItems,
          qualifications: qualificationItems,
          years_experience: experience,
          professional_bio: professionalBio.trim(),
        });
        toast.success("Your teacher application was updated and resubmitted for review.");
      } else {
        await api.submitTeacherApplication({
          application_type: applicationType,
          ...(applicationType === "school"
            ? schoolId
              ? { school_id: schoolId }
              : {
                  school_name: schoolName.trim(),
                  school_contact_email: schoolEmail.trim(),
                  ...(schoolWebsite.trim() ? { school_website: schoolWebsite.trim() } : {}),
                }
            : {}),
          subjects: subjectItems,
          qualifications: qualificationItems,
          years_experience: experience,
          professional_bio: professionalBio.trim(),
        });
        toast.success("Your teacher application has been submitted for review.");
      }
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not submit your teacher application.");
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  };

  const handleWithdraw = async () => {
    if (!application || !isOpen) return;
    setWithdrawing(true);
    setError(null);
    try {
      await api.withdrawTeacherApplication(application.id);
      toast.success("Your application has been withdrawn.");
      await load();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not withdraw your application.");
      setError(message);
      toast.error(message);
    } finally {
      setWithdrawing(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-4xl py-12">
        <Loader text="Loading teacher application..." />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="space-y-2 border-b border-border pb-5">
        <div className="flex items-center gap-2 text-primary">
          <GraduationCap className="size-5" />
          <span className="text-xs font-semibold uppercase tracking-wide">Teacher onboarding</span>
        </div>
        <h1 className="text-2xl font-bold font-serif text-foreground sm:text-3xl">
          {isApproved ? "Teacher affiliation" : "Apply to become a teacher"}
        </h1>
        <p className="max-w-2xl text-sm text-foreground-muted">
          Apply as an independent teacher or request affiliation with a verified school.
          Teacher access is granted only after administrator review.
        </p>
      </header>

      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {application ? (
        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase text-foreground-muted">Latest application</p>
              <h2 className="font-semibold text-foreground">
                {application.application_type === "independent" ? "Independent teacher" : application.school_name || "School-affiliated teacher"}
              </h2>
            </div>
            <Badge variant={statusVariant(application.status)}>{application.status.replaceAll("_", " ")}</Badge>
          </div>
          <p className="text-xs text-foreground-muted">
            Submitted {new Date(application.submitted_at).toLocaleString()}
            {application.school_name ? ` · ${application.school_name}` : ""}
          </p>
          {application.review_note ? (
            <div className="rounded-lg border border-border bg-background p-3">
              <p className="text-xs font-semibold text-foreground">Administrator feedback</p>
              <p className="mt-1 whitespace-pre-wrap text-sm text-foreground-muted">{application.review_note}</p>
            </div>
          ) : null}
          {application.status === "approved" ? (
            <p className="flex items-center gap-2 text-sm text-success">
              <CheckCircle2 className="size-4" />
              Your teacher application has been approved.
            </p>
          ) : application.status === "pending" ? (
            <p className="flex items-center gap-2 text-sm text-foreground-muted">
              <Clock3 className="size-4" />
              Your application is awaiting administrator review.
            </p>
          ) : null}
        </Card>
      ) : null}

      {teacherProfile ? (
        <Card className="space-y-2">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-semibold text-foreground">Teacher profile</h2>
            <Badge variant={statusVariant(teacherProfile.verification_status)}>
              {teacherProfile.verification_status}
            </Badge>
          </div>
          <p className="text-sm text-foreground-muted">
            {teacherProfile.application_type === "independent" ? "Independent teacher" : "School-affiliated teacher"}
            {" · "}{teacherProfile.subjects.join(", ")}
          </p>
          {teacherProfile.verification_status === "suspended" ? (
            <p className="text-sm text-warning">
              Your teacher access is suspended. Submit an updated application for administrator review.
            </p>
          ) : null}
        </Card>
      ) : null}

      <Card className="space-y-5">
        <div>
          <h2 className="text-lg font-semibold text-foreground">
            {isEditing ? "Update your application" : isApproved ? "Request an affiliation change" : "Application details"}
          </h2>
          <p className="mt-1 text-xs text-foreground-muted">
            Applications are available to accounts that have confirmed they are 18 or older. The API checks your age declaration and onboarding status.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5">
          {!isEditing ? (
            <fieldset className="space-y-3">
              <legend className="text-sm font-semibold text-foreground">Teacher type</legend>
              <div className="grid gap-3 sm:grid-cols-2">
                {([
                  ["independent", "Independent teacher", "Teach learners through direct, approved assignments."],
                  ["school", "School-affiliated teacher", "Request to join a verified school or register a school for review."],
                ] as const).map(([value, title, description]) => (
                  <label key={value} className={`flex cursor-pointer gap-3 rounded-xl border p-4 ${applicationType === value ? "border-primary bg-primary/5" : "border-border"}`}>
                    <input
                      type="radio"
                      name="application_type"
                      value={value}
                      checked={applicationType === value}
                      onChange={() => {
                        setApplicationType(value);
                        setSchoolId("");
                      }}
                      className="mt-1 accent-primary"
                    />
                    <span>
                      <span className="block text-sm font-semibold text-foreground">{title}</span>
                      <span className="mt-1 block text-xs text-foreground-muted">{description}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          ) : (
            <p className="rounded-lg bg-background p-3 text-sm text-foreground-muted">
              Application type and school affiliation cannot be changed while an application is under review.
            </p>
          )}

          {applicationType === "school" && !isEditing ? (
            <div className="space-y-3 rounded-xl border border-border p-4">
              <label className="block space-y-1.5">
                <span className="text-sm font-medium text-foreground">Verified school</span>
                <select
                  value={schoolId || "new"}
                  onChange={(event) => setSchoolId(event.target.value === "new" ? "" : event.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground"
                >
                  <option value="new">My school is not listed — register it</option>
                  {schools.map((school) => (
                    <option key={school.id} value={school.id}>{school.name}</option>
                  ))}
                </select>
              </label>
              {!schoolId ? (
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="space-y-1.5">
                    <span className="text-sm font-medium text-foreground">School name</span>
                    <input value={schoolName} onChange={(event) => setSchoolName(event.target.value)} maxLength={180} required className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground" placeholder="School or organisation name" />
                  </label>
                  <label className="space-y-1.5">
                    <span className="text-sm font-medium text-foreground">School contact email</span>
                    <input type="email" value={schoolEmail} onChange={(event) => setSchoolEmail(event.target.value)} maxLength={320} required className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground" placeholder="admin@school.ac.ke" />
                  </label>
                  <label className="space-y-1.5 sm:col-span-2">
                    <span className="text-sm font-medium text-foreground">School website (optional)</span>
                    <input type="url" value={schoolWebsite} onChange={(event) => setSchoolWebsite(event.target.value)} maxLength={512} className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground" placeholder="https://school.ac.ke" />
                  </label>
                </div>
              ) : selectedSchool ? (
                <p className="text-xs text-foreground-muted">
                  You are requesting teacher membership at {selectedSchool.name}. The school will be shown this request for review.
                </p>
              ) : null}
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="space-y-1.5">
              <span className="text-sm font-medium text-foreground">Subjects (comma-separated)</span>
              <input value={subjects} onChange={(event) => setSubjects(event.target.value)} required maxLength={1200} className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground" placeholder="Mathematics, Physics, Chemistry" />
            </label>
            <label className="space-y-1.5">
              <span className="text-sm font-medium text-foreground">Qualifications (comma-separated)</span>
              <input value={qualifications} onChange={(event) => setQualifications(event.target.value)} required maxLength={1200} className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground" placeholder="BEd, PGDE, BSc Mathematics" />
            </label>
            <label className="space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-foreground">Years of teaching experience</span>
              <input type="number" min={0} max={60} step={1} value={yearsExperience} onChange={(event) => setYearsExperience(event.target.value)} required className="w-full rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground sm:max-w-xs" />
            </label>
            <label className="space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium text-foreground">Professional summary</span>
              <textarea value={professionalBio} onChange={(event) => setProfessionalBio(event.target.value)} required minLength={30} maxLength={2000} rows={5} className="w-full resize-y rounded-lg border border-border bg-background px-3 py-2.5 text-sm text-foreground" placeholder="Describe your teaching experience, subjects, qualifications, and approach to helping learners." />
              <span className="text-xs text-foreground-muted">{professionalBio.trim().length}/2000 characters (minimum 30).</span>
            </label>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={saving || withdrawing}>
              {saving ? <Loader2 className="mr-2 size-4 animate-spin" /> : <Send className="mr-2 size-4" />}
              {saving ? "Submitting…" : isEditing ? "Update application" : "Submit application"}
            </Button>
            {isEditing ? (
              <Button type="button" variant="outline" disabled={saving || withdrawing} onClick={handleWithdraw}>
                {withdrawing ? "Withdrawing…" : "Withdraw application"}
              </Button>
            ) : null}
            <Button type="button" variant="outline" disabled={saving || withdrawing} onClick={() => void refresh()}>
              Refresh status
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
};
