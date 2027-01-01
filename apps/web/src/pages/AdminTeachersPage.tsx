import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, GraduationCap, Loader2, RefreshCw, School } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import { AdminSchoolMembershipsSection } from "./AdminSchoolMembershipsSection";
import type { AdminSchool, AdminTeacherApplication } from "../api/client";

type AdminTab = "applications" | "schools" | "memberships";

function badgeVariant(status: string): "success" | "warning" | "danger" | "info" {
  if (status === "approved" || status === "verified") return "success";
  if (status === "rejected" || status === "suspended") return "danger";
  if (status === "pending" || status === "needs_information") return "warning";
  return "info";
}

export const AdminTeachersPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<AdminTab>("applications");
  const [applicationStatus, setApplicationStatus] = useState("pending");
  const [schoolStatus, setSchoolStatus] = useState("pending");
  const [applications, setApplications] = useState<AdminTeacherApplication[]>([]);
  const [schools, setSchools] = useState<AdminSchool[]>([]);
  const [applicationNotes, setApplicationNotes] = useState<Record<string, string>>({});
  const [schoolNotes, setSchoolNotes] = useState<Record<string, string>>({});
  const [newSchoolName, setNewSchoolName] = useState("");
  const [newSchoolEmail, setNewSchoolEmail] = useState("");
  const [newSchoolCountry, setNewSchoolCountry] = useState("KE");
  const [creatingSchool, setCreatingSchool] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (tab === "applications") {
      return {
        kind: "applications" as const,
        result: await api.listAdminTeacherApplications({
          ...(applicationStatus === "all" ? {} : { status: applicationStatus }),
          limit: 100,
        }),
      };
    }
    return {
      kind: "schools" as const,
      result: await api.listAdminTeacherSchools({
        ...(schoolStatus === "all" ? {} : { status: schoolStatus }),
        limit: 100,
      }),
    };
  }, [api, tab, applicationStatus, schoolStatus]);

  const applyLoadedData = useCallback((data: Awaited<ReturnType<typeof load>>) => {
    if (data.kind === "applications") setApplications(data.result.items);
    else setSchools(data.result.items);
  }, []);

  const refresh = useCallback(async () => {
    if (tab === "memberships") return;
    setLoading(true);
    setError(null);
    try {
      applyLoadedData(await load());
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load teacher administration records."));
    } finally {
      setLoading(false);
    }
  }, [applyLoadedData, load, tab]);

  useEffect(() => {
    if (tab === "memberships") return;
    let active = true;
    void load()
      .then((data) => {
        if (!active) return;
        applyLoadedData(data);
        setError(null);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(getFriendlyErrorMessage(err, "Could not load teacher administration records."));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [applyLoadedData, load, tab]);

  const reviewApplication = async (
    application: AdminTeacherApplication,
    status: "approved" | "rejected" | "needs_information",
  ) => {
    const note = (applicationNotes[application.id] ?? "").trim();
    if ((status === "rejected" || status === "needs_information") && !note) {
      setError("Add an administrator note before rejecting or requesting more information.");
      return;
    }
    if (
      status === "approved" &&
      application.application_type === "school" &&
      application.school_status !== "verified"
    ) {
      setError("Verify the school before approving this teacher application.");
      return;
    }

    setBusyId(application.id);
    setError(null);
    try {
      await api.reviewAdminTeacherApplication(application.id, {
        status,
        ...(note ? { review_note: note } : {}),
      });
      toast.success(
        status === "approved"
          ? "Teacher application approved."
          : status === "rejected"
            ? "Teacher application rejected."
            : "More information requested.",
      );
      applyLoadedData(await load());
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not review this teacher application.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  const reviewSchool = async (
    school: AdminSchool,
    status: "verified" | "rejected" | "suspended",
  ) => {
    const note = (schoolNotes[school.id] ?? "").trim();
    if ((status === "rejected" || status === "suspended") && !note) {
      setError("Add an administrator note before rejecting or suspending a school.");
      return;
    }
    setBusyId(school.id);
    setError(null);
    try {
      await api.reviewAdminTeacherSchool(school.id, {
        status,
        ...(note ? { review_note: note } : {}),
      });
      toast.success(
        status === "verified"
          ? "School verified."
          : status === "rejected"
            ? "School rejected."
            : "School suspended.",
      );
      applyLoadedData(await load());
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not update this school.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  const handleCreateSchool = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!newSchoolName.trim()) {
      toast.error("School name is required.");
      return;
    }
    setCreatingSchool(true);
    setError(null);
    try {
      await api.createAdminSchool({
        name: newSchoolName.trim(),
        contact_email: newSchoolEmail.trim() || null,
        country: newSchoolCountry.trim() || "KE",
        status: "verified",
      });
      toast.success(`Created verified school "${newSchoolName.trim()}".`);
      setNewSchoolName("");
      setNewSchoolEmail("");
      setSchoolStatus("verified");
      applyLoadedData({
        kind: "schools" as const,
        result: await api.listAdminTeacherSchools({ status: "verified", limit: 100 }),
      });
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not create school.");
      setError(message);
      toast.error(message);
    } finally {
      setCreatingSchool(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-primary">
            <GraduationCap className="size-5" />
            <span className="text-xs font-semibold uppercase tracking-wide">People and access</span>
          </div>
          <h1 className="text-2xl font-bold font-serif text-foreground sm:text-3xl">
            Teacher administration
          </h1>
          <p className="max-w-2xl text-sm text-foreground-muted">
            Review teacher applications, verify schools, and control teacher onboarding approval.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw className={`mr-2 size-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </header>

      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        <Button
          variant={tab === "applications" ? "primary" : "outline"}
          size="sm"
          onClick={() => setTab("applications")}
        >
          Applications
        </Button>
        <Button
          variant={tab === "schools" ? "primary" : "outline"}
          size="sm"
          onClick={() => setTab("schools")}
        >
          Schools
        </Button>
        <Button
          variant={tab === "memberships" ? "primary" : "outline"}
          size="sm"
          onClick={() => setTab("memberships")}
        >
          Student memberships
        </Button>
      </div>

      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {tab === "applications" ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-foreground-muted">
              {applications.length} applications loaded
            </p>
            <select
              value={applicationStatus}
              onChange={(event) => setApplicationStatus(event.target.value)}
              className="rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
            >
              <option value="pending">Pending review</option>
              <option value="needs_information">Needs information</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="withdrawn">Withdrawn</option>
              <option value="all">All statuses</option>
            </select>
          </div>
          {loading ? (
            <Loader text="Loading teacher applications..." />
          ) : applications.length === 0 ? (
            <Card className="py-10 text-center">
              <GraduationCap className="mx-auto size-8 text-foreground-muted" />
              <p className="mt-3 font-semibold text-foreground">No applications found</p>
              <p className="mt-1 text-sm text-foreground-muted">
                Applications matching this filter will appear here.
              </p>
            </Card>
          ) : (
            applications.map((application) => (
              <Card key={application.id} className="space-y-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1">
                    <h2 className="font-semibold text-foreground">
                      {application.user_display_name ||
                        application.user_email ||
                        application.user_id}
                    </h2>
                    <p className="text-xs text-foreground-muted">
                      {application.user_email || application.user_id}
                    </p>
                    <p className="text-sm text-foreground">
                      {application.application_type === "independent"
                        ? "Independent teacher"
                        : application.school_name || "School-affiliated teacher"}
                      {" · "}
                      {application.years_experience} years experience
                    </p>
                  </div>
                  <Badge variant={badgeVariant(application.status)}>
                    {application.status.replaceAll("_", " ")}
                  </Badge>
                </div>
                <div className="grid gap-3 text-sm sm:grid-cols-2">
                  <div>
                    <p className="text-xs font-semibold uppercase text-foreground-muted">
                      Subjects
                    </p>
                    <p className="mt-1 text-foreground">{application.subjects.join(", ")}</p>
                  </div>
                  <div>
                    <p className="text-xs font-semibold uppercase text-foreground-muted">
                      Qualifications
                    </p>
                    <p className="mt-1 text-foreground">{application.qualifications.join(", ")}</p>
                  </div>
                  <div className="sm:col-span-2">
                    <p className="text-xs font-semibold uppercase text-foreground-muted">
                      Professional summary
                    </p>
                    <p className="mt-1 whitespace-pre-wrap text-foreground">
                      {application.professional_bio}
                    </p>
                  </div>
                </div>
                {application.application_type === "school" ? (
                  <div className="rounded-lg border border-border bg-background p-3 text-sm">
                    <div className="flex items-center gap-2">
                      <School className="size-4 text-primary" />
                      <span className="font-medium text-foreground">
                        {application.school_name || "School affiliation"}
                      </span>
                      {application.school_status ? (
                        <Badge variant={badgeVariant(application.school_status)}>
                          {application.school_status}
                        </Badge>
                      ) : null}
                    </div>
                    {application.school_status !== "verified" ? (
                      <p className="mt-2 text-xs text-warning">
                        The school must be verified before this teacher can be approved.
                      </p>
                    ) : null}
                  </div>
                ) : null}
                {application.review_note ? (
                  <p className="rounded-lg bg-background p-3 text-sm text-foreground-muted">
                    Previous review: {application.review_note}
                  </p>
                ) : null}
                {["pending", "needs_information"].includes(application.status) ? (
                  <>
                    <textarea
                      value={applicationNotes[application.id] ?? ""}
                      onChange={(event) =>
                        setApplicationNotes((current) => ({
                          ...current,
                          [application.id]: event.target.value,
                        }))
                      }
                      rows={2}
                      maxLength={2000}
                      placeholder="Administrator note (required for rejection or information request)"
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        disabled={
                          busyId === application.id ||
                          (application.application_type === "school" &&
                            application.school_status !== "verified")
                        }
                        onClick={() => void reviewApplication(application, "approved")}
                      >
                        {busyId === application.id ? (
                          <Loader2 className="mr-2 size-4 animate-spin" />
                        ) : (
                          <CheckCircle2 className="mr-2 size-4" />
                        )}
                        Approve teacher
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busyId === application.id}
                        onClick={() => void reviewApplication(application, "needs_information")}
                      >
                        Request information
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        disabled={busyId === application.id}
                        onClick={() => void reviewApplication(application, "rejected")}
                      >
                        Reject
                      </Button>
                    </div>
                  </>
                ) : null}
              </Card>
            ))
          )}
        </>
      ) : tab === "schools" ? (
        <div className="space-y-4">
          <Card className="p-4">
            <form
              onSubmit={(e) => void handleCreateSchool(e)}
              className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end"
            >
              <div>
                <label className="block text-xs font-medium text-foreground-muted mb-1">
                  New School Name
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  value={newSchoolName}
                  onChange={(e) => setNewSchoolName(e.target.value)}
                  placeholder="e.g. Alliance High School"
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-foreground-muted mb-1">
                  Contact Email
                </label>
                <input
                  type="email"
                  value={newSchoolEmail}
                  onChange={(e) => setNewSchoolEmail(e.target.value)}
                  placeholder="info@school.ac.ke"
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-foreground-muted mb-1">
                  Country
                </label>
                <input
                  type="text"
                  value={newSchoolCountry}
                  onChange={(e) => setNewSchoolCountry(e.target.value)}
                  placeholder="KE"
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                />
              </div>
              <Button type="submit" size="sm" disabled={creatingSchool}>
                {creatingSchool ? "Creating..." : "Create Verified School"}
              </Button>
            </form>
          </Card>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-foreground-muted">{schools.length} schools loaded</p>
            <select
              value={schoolStatus}
              onChange={(event) => setSchoolStatus(event.target.value)}
              className="rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
            >
              <option value="pending">Pending verification</option>
              <option value="verified">Verified</option>
              <option value="rejected">Rejected</option>
              <option value="suspended">Suspended</option>
              <option value="all">All statuses</option>
            </select>
          </div>
          {loading ? (
            <Loader text="Loading schools..." />
          ) : schools.length === 0 ? (
            <Card className="py-10 text-center">
              <School className="mx-auto size-8 text-foreground-muted" />
              <p className="mt-3 font-semibold text-foreground">No schools found</p>
              <p className="mt-1 text-sm text-foreground-muted">
                School registrations matching this filter will appear here.
              </p>
            </Card>
          ) : (
            schools.map((school) => (
              <Card key={school.id} className="space-y-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-semibold text-foreground">{school.name}</h2>
                    <p className="text-sm text-foreground-muted">
                      {school.contact_email || "No contact email provided"}
                    </p>
                    {school.website ? (
                      <a
                        href={school.website}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs text-primary underline"
                      >
                        {school.website}
                      </a>
                    ) : null}
                    {school.address ? (
                      <p className="text-xs text-foreground-muted">{school.address}</p>
                    ) : null}
                  </div>
                  <Badge variant={badgeVariant(school.status)}>{school.status}</Badge>
                </div>
                {school.review_note ? (
                  <p className="rounded-lg bg-background p-3 text-sm text-foreground-muted">
                    {school.review_note}
                  </p>
                ) : null}
                <textarea
                  value={schoolNotes[school.id] ?? ""}
                  onChange={(event) =>
                    setSchoolNotes((current) => ({ ...current, [school.id]: event.target.value }))
                  }
                  rows={2}
                  maxLength={2000}
                  placeholder="Administrator note (required for rejection or suspension)"
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                />
                <div className="flex flex-wrap gap-2">
                  {school.status !== "verified" ? (
                    <Button
                      size="sm"
                      disabled={busyId === school.id}
                      onClick={() => void reviewSchool(school, "verified")}
                    >
                      <CheckCircle2 className="mr-2 size-4" /> Verify school
                    </Button>
                  ) : null}
                  {school.status !== "rejected" ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === school.id}
                      onClick={() => void reviewSchool(school, "rejected")}
                    >
                      Reject
                    </Button>
                  ) : null}
                  {school.status !== "suspended" ? (
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={busyId === school.id}
                      onClick={() => void reviewSchool(school, "suspended")}
                    >
                      Suspend
                    </Button>
                  ) : null}
                </div>
              </Card>
            ))
          )}
        </div>
      ) : (
        <AdminSchoolMembershipsSection />
      )}
    </div>
  );
};
