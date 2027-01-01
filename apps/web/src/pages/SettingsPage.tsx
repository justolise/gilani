import React, { useEffect, useState } from "react";
import { useAuth } from "../context/useAuth";
import { useTheme } from "../context/useTheme";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import {
  Download,
  Trash2,
  Sun,
  Moon,
  Laptop,
  User,
  Shield,
  Bell,
  AlertTriangle,
  Sparkles,
} from "lucide-react";
import { Card, Button, Input } from "../components/ui";
import { cn } from "../components/ui/cn";
import { PushNotificationSettings } from "../components/PushNotificationSettings";

type Theme = "system" | "light" | "dark";

export const SettingsPage: React.FC = () => {
  const { user, signOut, api } = useAuth();
  const isStudent = user?.role === "student";
  const { theme, setTheme } = useTheme();
  const toast = useToast();
  const [tutorTone, setTutorTone] = useState("encouraging");
  const [tutorStyle, setTutorStyle] = useState("socratic");
  const [tutorDepth, setTutorDepth] = useState("standard");
  const [savingTutor, setSavingTutor] = useState(false);
  const [revisionRemindersEnabled, setRevisionRemindersEnabled] = useState(true);
  const [customPreferences, setCustomPreferences] = useState<Record<string, unknown>>({});
  const [savingRevisionReminders, setSavingRevisionReminders] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [deletionStep, setDeletionStep] = useState<"idle" | "confirm" | "otp">("idle");
  const [otp, setOtp] = useState("");
  const [statusMsg, setStatusMsg] = useState<{ text: string; type: "success" | "error" } | null>(
    null,
  );

  useEffect(() => {
    let ignore = false;
    async function loadSettings() {
      try {
        const res = await api.getSettings();
        if (!ignore && isStudent && res?.pedagogy) {
          setTutorTone(res.pedagogy.tutor_tone || "encouraging");
          setTutorStyle(res.pedagogy.tutor_style || "socratic");
          setTutorDepth(res.pedagogy.tutor_depth || "standard");
          const preferences = res.custom_preferences ?? {};
          setCustomPreferences(preferences);
          setRevisionRemindersEnabled(preferences.revisionReminders !== false);
        }
      } catch {
        // Keep defaults if settings endpoint fails
      }
    }
    loadSettings();
    return () => {
      ignore = true;
    };
  }, [api, isStudent]);

  const handleRevisionRemindersChange = async (enabled: boolean) => {
    const previous = revisionRemindersEnabled;
    const nextPreferences = { ...customPreferences, revisionReminders: enabled };
    setRevisionRemindersEnabled(enabled);
    setSavingRevisionReminders(true);
    try {
      const updated = await api.updateSettings({ custom_preferences: nextPreferences });
      const savedPreferences = updated.custom_preferences ?? nextPreferences;
      setCustomPreferences(savedPreferences);
      setRevisionRemindersEnabled(savedPreferences.revisionReminders !== false);
      toast.success(enabled ? "Revision reminders enabled." : "Revision reminders disabled.");
    } catch (error: unknown) {
      setRevisionRemindersEnabled(previous);
      toast.error(getFriendlyErrorMessage(error, "Could not update revision reminders."));
    } finally {
      setSavingRevisionReminders(false);
    }
  };

  const handleSaveTutorSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingTutor(true);
    setStatusMsg(null);
    try {
      await api.updateSettings({
        pedagogy: {
          tutor_tone: tutorTone,
          tutor_style: tutorStyle,
          tutor_depth: tutorDepth,
        },
      });
      setStatusMsg({ text: "AI Tutor preferences saved.", type: "success" });
      toast.success("AI Tutor preferences saved.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not save AI Tutor preferences.");
      setStatusMsg({ text: msg, type: "error" });
      toast.error(msg);
    } finally {
      setSavingTutor(false);
    }
  };

  const handleExportData = async () => {
    setExporting(true);
    setStatusMsg(null);
    try {
      const blob = await api.exportDataArchive();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `gilaniai-account-export-${user?.id || "account"}.zip`;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setStatusMsg({ text: "Data export downloaded successfully.", type: "success" });
    } catch {
      setStatusMsg({ text: "Failed to export data. Please try again.", type: "error" });
    } finally {
      setExporting(false);
    }
  };

  const handleRequestDeletion = async () => {
    setStatusMsg(null);
    try {
      await api.requestAccountDeletion();
      setDeletionStep("otp");
      setStatusMsg({
        text: "A verification code has been sent. Enter it to confirm permanent account deletion.",
        type: "success",
      });
    } catch {
      setStatusMsg({
        text: "Failed to initiate account deletion. Please try again.",
        type: "error",
      });
    }
  };

  const handleConfirmDeletion = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    try {
      await api.confirmAccountDeletion(otp);
      signOut();
    } catch {
      setStatusMsg({ text: "Invalid or expired verification code.", type: "error" });
    }
  };

  const themeOptions: { value: Theme; label: string; icon: React.ReactNode }[] = [
    { value: "system", label: "System", icon: <Laptop className="h-4 w-4" /> },
    { value: "light", label: "Light", icon: <Sun className="h-4 w-4" /> },
    { value: "dark", label: "Dark", icon: <Moon className="h-4 w-4" /> },
  ];

  return (
    <div className="app-page app-page-reading space-y-8">
      <div className="app-page-header border-b border-border pb-6">
        <div>
          <p className="app-page-eyebrow">Personalise GilaniAI</p>
          <h1 className="app-page-title text-2xl font-bold font-serif text-foreground tracking-tight">
            Settings & Preferences
          </h1>
          <p className="app-page-description text-xs text-foreground-muted mt-1">
            Manage your account, appearance, and security settings.
          </p>
        </div>
      </div>

      {/* Status feedback */}
      {statusMsg && (
        <div
          role="alert"
          className={cn(
            "rounded-xl px-4 py-3 text-xs font-medium border",
            statusMsg.type === "success"
              ? "bg-success/8 text-success border-success/20"
              : "bg-danger/8 text-danger border-danger/20",
          )}
        >
          {statusMsg.text}
        </div>
      )}

      {/* Profile Summary */}
      <Card>
        <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
          <User className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold text-foreground">Account Information</h2>
        </div>
        <dl className="space-y-3 text-xs">
          {user?.email && (
            <div className="flex justify-between">
              <dt className="text-foreground-muted">Email</dt>
              <dd className="font-medium text-foreground">{user.email}</dd>
            </div>
          )}
          {user?.phone && (
            <div className="flex justify-between">
              <dt className="text-foreground-muted">Phone</dt>
              <dd className="font-medium text-foreground">{user.phone}</dd>
            </div>
          )}
          <div className="flex justify-between">
            <dt className="text-foreground-muted">Account role</dt>
            <dd className="font-semibold capitalize text-foreground">{user?.role}</dd>
          </div>
          {isStudent && user?.curriculum && (
            <div className="flex justify-between">
              <dt className="text-foreground-muted">Curriculum</dt>
              <dd className="font-medium text-foreground">{user.curriculum}</dd>
            </div>
          )}
        </dl>
      </Card>

      {/* Privacy and analytics preferences */}
      <Card>
        <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
          <Shield className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold text-foreground">Privacy & Cookies</h2>
        </div>
        <p className="mb-4 text-xs leading-relaxed text-foreground-muted">
          Essential storage keeps GilaniAI secure and working. Optional analytics are only enabled
          when you give permission. You can review, change, or withdraw that choice.
        </p>
        <Button
          type="button"
          variant="outline"
          onClick={() => window.dispatchEvent(new Event("gilani:open-cookie-settings"))}
        >
          Manage cookie preferences
        </Button>
      </Card>

      {isStudent && (
        <>
          {/* AI Tutor Preferences */}
          <Card>
            <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
              <Sparkles className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold text-foreground">AI Tutor Preferences</h2>
            </div>
            <form onSubmit={handleSaveTutorSettings} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="space-y-1.5">
                  <label
                    htmlFor="tutor-tone"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Tutor Tone
                  </label>
                  <select
                    id="tutor-tone"
                    value={tutorTone}
                    onChange={(e) => setTutorTone(e.target.value)}
                    className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                  >
                    <option value="encouraging">Encouraging</option>
                    <option value="friendly">Warm &amp; Friendly</option>
                    <option value="direct">Direct &amp; Concise</option>
                    <option value="rigorous">Rigorous / Academic</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="tutor-style"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Teaching Style
                  </label>
                  <select
                    id="tutor-style"
                    value={tutorStyle}
                    onChange={(e) => setTutorStyle(e.target.value)}
                    className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                  >
                    <option value="socratic">Socratic (Guided)</option>
                    <option value="explanatory">Step-by-Step Explanations</option>
                    <option value="inquiry-based">Inquiry-Based</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="tutor-depth"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Explanation Depth
                  </label>
                  <select
                    id="tutor-depth"
                    value={tutorDepth}
                    onChange={(e) => setTutorDepth(e.target.value)}
                    className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                  >
                    <option value="foundational">Foundational (Basics)</option>
                    <option value="standard">Standard</option>
                    <option value="advanced">Advanced / Derivations</option>
                    <option value="exam_prep">Exam Prep (Mark Scheme)</option>
                  </select>
                </div>
              </div>
              <div className="flex justify-end">
                <Button type="submit" size="sm" disabled={savingTutor}>
                  {savingTutor ? "Saving..." : "Save Tutor Preferences"}
                </Button>
              </div>
            </form>
          </Card>
        </>
      )}

      {/* Appearance */}
      <Card>
        <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
          <Sun className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold text-foreground">Appearance</h2>
        </div>
        <p className="text-xs text-foreground-muted mb-4">
          Choose how GilaniAI looks. System follows your device preference automatically.
        </p>
        <div className="grid grid-cols-3 gap-2">
          {themeOptions.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setTheme(opt.value)}
              aria-pressed={theme === opt.value}
              className={cn(
                "flex min-h-20 flex-col items-center justify-center gap-2 rounded-xl border p-4 text-xs font-semibold transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                theme === opt.value
                  ? "border-primary bg-primary/8 text-primary shadow-xs"
                  : "border-border text-foreground-muted hover:border-primary/40 hover:text-foreground",
              )}
            >
              {opt.icon}
              <span>{opt.label}</span>
            </button>
          ))}
        </div>
      </Card>

      {/* Notifications */}
      <Card>
        <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
          <Bell className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold text-foreground">Notifications</h2>
        </div>
        <div className="mb-5 flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs font-semibold text-foreground">Revision reminders</p>
            <p className="mt-1 text-xs text-foreground-muted">
              Get an in-app reminder when a topic is due. Browser push is sent only when enabled
              below.
            </p>
          </div>
          <input
            id="revision-reminders"
            type="checkbox"
            aria-label="Enable revision reminders"
            checked={revisionRemindersEnabled}
            disabled={savingRevisionReminders}
            onChange={(event) => void handleRevisionRemindersChange(event.target.checked)}
            className="mt-1 size-4 shrink-0 accent-primary"
          />
        </div>
        <PushNotificationSettings />
      </Card>

      {/* Privacy & Data */}
      <Card>
        <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
          <Shield className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold text-foreground">Privacy & Data</h2>
        </div>
        <p className="text-xs text-foreground-muted mb-4">
          Download a ZIP containing your account records, learning history, notes, and original
          uploaded files, including supported chat attachments.
        </p>
        <Button
          variant="outline"
          size="sm"
          onClick={handleExportData}
          disabled={exporting}
          className="flex items-center gap-2"
        >
          <Download className="h-4 w-4" />
          <span>{exporting ? "Preparing export…" : "Download my data (.zip)"}</span>
        </Button>
      </Card>

      {/* Danger Zone */}
      <Card className="border-danger/20 bg-danger/4">
        <div className="flex items-center gap-3 border-b border-danger/20 pb-4 mb-4">
          <AlertTriangle className="h-4 w-4 text-danger" />
          <h2 className="text-sm font-semibold text-danger">Danger Zone</h2>
        </div>

        {deletionStep === "idle" && (
          <>
            <p className="text-xs text-foreground-muted mb-4">
              Permanently delete your account and erase your personal profile and learning data.
              Some financial, audit, and guardian-consent evidence may be retained in pseudonymized
              form where required.
            </p>
            <Button
              variant="danger"
              size="sm"
              onClick={() => setDeletionStep("confirm")}
              className="flex items-center gap-2"
            >
              <Trash2 className="h-4 w-4" />
              <span>Delete my account</span>
            </Button>
          </>
        )}

        {deletionStep === "confirm" && (
          <div className="space-y-4">
            <p className="text-xs text-foreground-muted">
              We will send a one-time code to your registered email. Your profile and learning data
              will be erased after confirmation. Required financial and audit records may be
              retained without your direct account identifiers.
            </p>
            <div className="flex gap-2">
              <Button
                variant="danger"
                size="sm"
                onClick={handleRequestDeletion}
                className="flex items-center gap-2"
              >
                <span>Yes, send me a code</span>
              </Button>
              <Button variant="outline" size="sm" onClick={() => setDeletionStep("idle")}>
                Cancel
              </Button>
            </div>
          </div>
        )}

        {deletionStep === "otp" && (
          <form onSubmit={handleConfirmDeletion} className="space-y-4">
            <Input
              label="Verification code"
              type="text"
              inputMode="numeric"
              maxLength={6}
              required
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
              placeholder="Enter 6-digit code"
              helperText="Enter the code sent to your registered contact."
            />
            <div className="flex gap-2">
              <Button type="submit" variant="danger" size="sm" disabled={otp.length < 6}>
                Permanently delete account
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setDeletionStep("idle");
                  setOtp("");
                }}
              >
                Cancel
              </Button>
            </div>
          </form>
        )}
      </Card>
    </div>
  );
};
