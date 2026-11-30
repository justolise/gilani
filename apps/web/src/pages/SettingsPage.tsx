import React, { useState } from "react";
import { useAuth } from "../context/useAuth";
import { useTheme } from "../context/useTheme";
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
} from "lucide-react";
import { Card, Button, Input } from "../components/ui";
import { cn } from "../components/ui/cn";
import { ENV } from "../config/env";

type Theme = "system" | "light" | "dark";

export const SettingsPage: React.FC = () => {
  const { user, signOut, token } = useAuth();
  const { theme, setTheme } = useTheme();
  const [exporting, setExporting] = useState(false);
  const [deletionStep, setDeletionStep] = useState<"idle" | "confirm" | "otp">("idle");
  const [otp, setOtp] = useState("");
  const [statusMsg, setStatusMsg] = useState<{ text: string; type: "success" | "error" } | null>(
    null,
  );

  const handleExportData = async () => {
    setExporting(true);
    setStatusMsg(null);
    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/settings/export`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to export data");
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `gilani-data-${user?.id || "export"}.json`;
      a.click();
      URL.revokeObjectURL(url);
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
      const res = await fetch(`${ENV.API_BASE_URL}/v1/settings/request-deletion`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to request deletion");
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
      const res = await fetch(`${ENV.API_BASE_URL}/v1/settings/confirm-deletion`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ otp }),
      });
      if (!res.ok) throw new Error("Invalid or expired code");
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
    <div className="max-w-2xl mx-auto space-y-8">
      <div className="border-b border-border pb-6">
        <h1 className="text-2xl font-bold font-serif text-foreground tracking-tight">
          Settings & Preferences
        </h1>
        <p className="text-xs text-foreground-muted mt-1">
          Manage your account, appearance, and security settings.
        </p>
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
          {user?.curriculum && (
            <div className="flex justify-between">
              <dt className="text-foreground-muted">Curriculum</dt>
              <dd className="font-medium text-foreground">{user.curriculum}</dd>
            </div>
          )}
        </dl>
      </Card>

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
              onClick={() => setTheme(opt.value)}
              className={cn(
                "flex flex-col items-center gap-2 rounded-xl border p-4 text-xs font-semibold transition-all duration-150",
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
        <p className="text-xs text-foreground-muted">
          Notification preferences are managed from the Notifications section. API-controlled
          delivery settings are shown there when available.
        </p>
      </Card>

      {/* Privacy & Data */}
      <Card>
        <div className="flex items-center gap-3 border-b border-border pb-4 mb-4">
          <Shield className="h-4 w-4 text-primary" />
          <h2 className="text-sm font-semibold text-foreground">Privacy & Data</h2>
        </div>
        <p className="text-xs text-foreground-muted mb-4">
          Download a copy of all your personal data stored on GilaniAI. This includes your
          conversations, notes, quiz results, and account information.
        </p>
        <Button
          variant="outline"
          size="sm"
          onClick={handleExportData}
          disabled={exporting}
          className="flex items-center gap-2"
        >
          <Download className="h-4 w-4" />
          <span>{exporting ? "Preparing export…" : "Download my data"}</span>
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
              Permanently delete your account and all associated data. This action cannot be undone
              and your learning history, notes, and quiz results will be irrevocably removed.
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
              Are you sure? This will permanently erase your account, all conversations, notes, quiz
              history and billing records. We will send a verification code to confirm.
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
