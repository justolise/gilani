import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Clock3, RefreshCw, School, Search, XCircle } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { StudentSchoolMembership, VerifiedSchool } from "../api/client";

function badgeVariant(status: string): "success" | "warning" | "danger" | "info" {
  if (status === "active") return "success";
  if (status === "pending") return "warning";
  if (status === "rejected" || status === "revoked") return "danger";
  return "info";
}

export const StudentSchoolPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [schools, setSchools] = useState<VerifiedSchool[]>([]);
  const [memberships, setMemberships] = useState<StudentSchoolMembership[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [schoolResult, membershipResult] = await Promise.all([
        api.listVerifiedSchools({ limit: 100 }),
        api.listStudentSchoolMemberships(),
      ]);
      setSchools(schoolResult.items);
      setMemberships(membershipResult.items);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load school membership information."));
    } finally {
      setLoading(false);
    }
  }, [api]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      api.listVerifiedSchools({ limit: 100 }),
      api.listStudentSchoolMemberships(),
    ])
      .then(([schoolResult, membershipResult]) => {
        if (!active) return;
        setSchools(schoolResult.items);
        setMemberships(membershipResult.items);
        setError(null);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(
            getFriendlyErrorMessage(err, "Could not load school membership information."),
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [api]);

  const membershipBySchool = useMemo(
    () => new Map(memberships.map((membership) => [membership.school_id, membership])),
    [memberships],
  );
  const filteredSchools = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return schools;
    return schools.filter(
      (school) =>
        school.name.toLowerCase().includes(query) ||
        school.country.toLowerCase().includes(query) ||
        (school.address ?? "").toLowerCase().includes(query),
    );
  }, [schools, search]);

  const requestMembership = async (school: VerifiedSchool) => {
    setBusyId(school.id);
    setError(null);
    try {
      await api.requestStudentSchoolMembership(school.id);
      toast.success(`School membership request sent to ${school.name}.`);
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not request school membership.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  const withdrawMembership = async (membership: StudentSchoolMembership) => {
    setBusyId(membership.id);
    setError(null);
    try {
      await api.withdrawStudentSchoolMembership(membership.id);
      toast.success("School membership request withdrawn.");
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not withdraw this request.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-primary">
            <School className="size-5" />
            <span className="text-xs font-semibold uppercase tracking-wide">School community</span>
          </div>
          <h1 className="text-2xl font-bold font-serif text-foreground sm:text-3xl">My School</h1>
          <p className="max-w-2xl text-sm text-foreground-muted">
            Request to join your verified school. A GilaniAI administrator reviews the request before school-affiliated teachers can find you in their school roster.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw className={`mr-2 size-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </header>

      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      <Card className="space-y-3">
        <div>
          <h2 className="font-semibold text-foreground">Your school memberships</h2>
          <p className="mt-1 text-xs text-foreground-muted">
            Membership approval only adds you to the school's roster. A teacher still needs your separate acceptance before accessing your permitted learning profile.
          </p>
        </div>
        {memberships.length === 0 ? (
          <p className="text-sm text-foreground-muted">You have not requested membership in a school.</p>
        ) : (
          <div className="space-y-2">
            {memberships.map((membership) => (
              <div key={membership.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3">
                <div className="min-w-0">
                  <p className="font-medium text-foreground">{membership.school_name}</p>
                  <p className="text-xs text-foreground-muted">{membership.country}</p>
                  {membership.review_note ? (
                    <p className="mt-1 text-xs text-foreground-muted">Review note: {membership.review_note}</p>
                  ) : null}
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={badgeVariant(membership.status)}>{membership.status}</Badge>
                  {membership.status === "pending" ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === membership.id}
                      onClick={() => void withdrawMembership(membership)}
                    >
                      {busyId === membership.id ? "Saving…" : "Withdraw"}
                    </Button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <section className="space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-semibold text-foreground">Verified schools</h2>
            <p className="text-xs text-foreground-muted">Only schools verified by GilaniAI are listed.</p>
          </div>
          <label className="relative block w-full sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-foreground-muted" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search schools"
              className="w-full rounded-lg border border-border bg-background py-2 pl-9 pr-3 text-sm text-foreground"
            />
          </label>
        </div>

        {loading ? (
          <Loader text="Loading verified schools..." />
        ) : filteredSchools.length === 0 ? (
          <Card className="py-8 text-center">
            <School className="mx-auto size-8 text-foreground-muted" />
            <p className="mt-3 font-semibold text-foreground">No verified schools found</p>
            <p className="mt-1 text-sm text-foreground-muted">Try another search or check again later.</p>
          </Card>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {filteredSchools.map((school) => {
              const membership = membershipBySchool.get(school.id);
              const blocked = membership?.status === "pending" || membership?.status === "active";
              return (
                <Card key={school.id} className="flex flex-col gap-3">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h3 className="font-semibold text-foreground">{school.name}</h3>
                      <p className="mt-1 text-xs text-foreground-muted">
                        {[school.address, school.country].filter(Boolean).join(" · ")}
                      </p>
                    </div>
                    <Badge variant="success">Verified</Badge>
                  </div>
                  <div className="mt-auto flex items-center justify-between gap-3">
                    {membership ? (
                      <span className="flex items-center gap-1 text-xs text-foreground-muted">
                        {membership.status === "active" ? <CheckCircle2 className="size-4 text-success" /> : null}
                        {membership.status === "pending" ? <Clock3 className="size-4 text-warning" /> : null}
                        {membership.status === "rejected" || membership.status === "revoked" ? <XCircle className="size-4 text-danger" /> : null}
                        {membership.status}
                      </span>
                    ) : (
                      <span className="text-xs text-foreground-muted">Not a member</span>
                    )}
                    <Button
                      size="sm"
                      disabled={blocked || busyId === school.id}
                      onClick={() => void requestMembership(school)}
                    >
                      {busyId === school.id
                        ? "Sending…"
                        : membership?.status === "active"
                          ? "Member"
                          : membership?.status === "pending"
                            ? "Awaiting review"
                            : membership
                              ? "Request again"
                              : "Request membership"}
                    </Button>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
};
