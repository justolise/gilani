import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, Loader2, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { getFriendlyErrorMessage } from "../lib/errors";

export function GuardianConsentPage() {
  const { api } = useAuth();
  const [params] = useSearchParams();
  const token =
    params.get("token") ?? new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
  const [name, setName] = useState("");
  const [relationship, setRelationship] = useState<"parent" | "legal_guardian">("parent");
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const decide = async (approve: boolean) => {
    if (!token || name.trim().length < 2 || (approve && !accepted)) return;
    setBusy(true);
    setError(null);
    try {
      const response = await api.confirmGuardianConsent({
        token,
        guardian_name: name.trim(),
        relationship,
        accepted: approve,
      });
      setResult(response.message);
    } catch (cause) {
      setError(getFriendlyErrorMessage(cause, "We could not record this decision."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="min-h-screen bg-background px-4 py-10 text-foreground">
      <section className="mx-auto max-w-xl rounded-2xl border border-border bg-surface p-6 shadow-sm sm:p-8">
        <div className="mb-5 flex items-center gap-3">
          <ShieldCheck className="size-7 text-primary" />
          <h1 className="text-2xl font-bold">Parent or guardian consent</h1>
        </div>
        {result ? (
          <div role="status" className="flex gap-3 rounded-xl bg-surface-muted p-4">
            <CheckCircle2 className="size-5 shrink-0 text-primary" />
            <p>{result}</p>
          </div>
        ) : !token ? (
          <p role="alert">
            This consent link is missing or invalid. Ask the learner to request a new link.
          </p>
        ) : (
          <>
            <p className="mb-5 text-sm text-foreground-muted">
              A learner under 18 is asking GilaniAI, operated by Olise Studios, to process personal
              and learning information so they can use the tutoring service. Review the details
              before deciding. This link verifies access to the email account; the relationship you
              select below is a declaration and is not independently verified.
            </p>
            <div className="mb-5 space-y-3 rounded-xl border border-border p-4 text-sm">
              <p className="font-semibold">Information and use</p>
              <ul className="list-disc space-y-1 pl-5 text-foreground-muted">
                <li>Account identifiers, contact details, display name, curriculum and class.</li>
                <li>
                  Study conversations, uploaded notes and attachments, quizzes, attempts and study
                  plans.
                </li>
                <li>Service and security logs needed to operate accounts and prevent abuse.</li>
                <li>
                  Configured cloud storage and AI providers process relevant study content to return
                  requested tutoring and learning features. AI may generate explanations and quiz
                  feedback; it does not make school admission or other legal decisions about the
                  learner.
                </li>
              </ul>
              <p className="text-foreground-muted">
                Providers may process data outside Kenya, where local privacy laws or government
                access rules may differ. Where required, GilaniAI uses contractual or other
                safeguards for transfers. Refusing means the learner account cannot be activated.
                Consent can be withdrawn by contacting support; withdrawal locks the learner
                account. Account deletion and statutory retention limits still apply. Read the{" "}
                <a
                  className="text-primary underline"
                  href="/privacy"
                  target="_blank"
                  rel="noreferrer"
                >
                  Privacy Policy
                </a>
                .
              </p>
            </div>
            <label className="mb-4 block text-sm font-medium">
              Your name
              <input
                className="mt-1 w-full rounded-lg border border-border bg-background p-3"
                value={name}
                onChange={(event) => setName(event.target.value)}
                maxLength={120}
                autoComplete="name"
              />
            </label>
            <label className="mb-4 block text-sm font-medium">
              I am the learner’s
              <select
                className="mt-1 w-full rounded-lg border border-border bg-background p-3"
                value={relationship}
                onChange={(event) =>
                  setRelationship(event.target.value as "parent" | "legal_guardian")
                }
              >
                <option value="parent">Parent</option>
                <option value="legal_guardian">Legal guardian</option>
              </select>
            </label>
            <label className="mb-5 flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={accepted}
                onChange={(event) => setAccepted(event.target.checked)}
                className="mt-1"
              />
              <span>
                I confirm that I am this learner’s parent or legal guardian and give permission for
                the personal data processing described above for GilaniAI’s learning service.
              </span>
            </label>
            {error ? (
              <p role="alert" className="mb-3 text-sm text-danger">
                {error}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={busy || name.trim().length < 2 || !accepted}
                onClick={() => void decide(true)}
                className="rounded-lg bg-primary px-4 py-3 font-semibold text-white disabled:opacity-50"
              >
                {busy ? <Loader2 className="size-5 animate-spin" /> : "Give consent"}
              </button>
              <button
                type="button"
                disabled={busy || name.trim().length < 2}
                onClick={() => void decide(false)}
                className="rounded-lg border border-border px-4 py-3 font-semibold disabled:opacity-50"
              >
                Decline
              </button>
            </div>
          </>
        )}
      </section>
    </main>
  );
}
