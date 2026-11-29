import React, { useState } from "react";
import { useAuth } from "../context/useAuth";
import { Download, Trash2 } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ENV } from "../config/env";

export const SettingsPage: React.FC = () => {
  const { user, logout, token } = useAuth();
  const [exporting, setExporting] = useState(false);
  const [deletionStep, setDeletionStep] = useState<"idle" | "requested">("idle");
  const [otp, setOtp] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const handleExportData = async () => {
    setExporting(true);
    setStatusMsg(null);
    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/settings/export`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to export");
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `gilani-student-data-${user?.id || "export"}.json`;
      a.click();
      setStatusMsg("Data export downloaded successfully.");
    } catch {
      setStatusMsg("Failed to export data.");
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
      setDeletionStep("requested");
      setStatusMsg("Verification code sent to your email/phone.");
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to initiate deletion");
    }
  };

  const handleConfirmDeletion = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/settings/confirm-deletion`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ otp }),
      });
      if (!res.ok) throw new Error("Invalid code");
      alert("Your account and all associated data have been permanently erased.");
      logout();
    } catch (err: unknown) {
      setStatusMsg(err instanceof Error ? err.message : "Invalid code. Deletion cancelled.");
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold font-serif tracking-tight text-foreground">
          Account & Privacy Settings
        </h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          Manage your personal details, data export, and privacy options (Kenya DPA 2019 / GDPR).
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-border bg-accent p-3.5 text-xs text-accent-foreground">
          {statusMsg}
        </div>
      )}

      {/* Profile Card */}
      <Card className="space-y-3">
        <h3 className="text-sm font-semibold text-foreground">Profile Information</h3>
        <div className="text-xs space-y-1.5 text-muted-foreground">
          <p>
            <strong className="text-foreground">Email:</strong> {user?.email || "Not provided"}
          </p>
          <p>
            <strong className="text-foreground">Roles:</strong>{" "}
            {user?.roles?.join(", ") || "student"}
          </p>
        </div>
      </Card>

      {/* Data Export */}
      <Card className="flex items-center justify-between p-5">
        <div>
          <h3 className="text-sm font-semibold text-foreground">Export Your Personal Data</h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            Download a complete JSON file of your study threads, quiz history, and planner progress.
          </p>
        </div>
        <Button variant="secondary" onClick={handleExportData} disabled={exporting}>
          <Download className="size-4" />
          <span>{exporting ? "Preparing..." : "Export"}</span>
        </Button>
      </Card>

      {/* Danger Zone */}
      <Card className="border-(--destructive)/30 space-y-3">
        <div>
          <h3 className="text-sm font-semibold text-destructive">
            Danger Zone: Permanent Account Deletion
          </h3>
          <p className="text-xs text-muted-foreground mt-0.5">
            Irrevocably erase your account, uploaded notes, conversation histories, and study plans.
          </p>
        </div>

        {deletionStep === "idle" ? (
          <Button variant="danger" size="sm" onClick={handleRequestDeletion}>
            <Trash2 className="size-4" />
            <span>Request Account Deletion Code</span>
          </Button>
        ) : (
          <form onSubmit={handleConfirmDeletion} className="flex gap-2 items-center pt-2">
            <input
              type="text"
              placeholder="Enter 6-digit confirmation OTP"
              required
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
              className="rounded-xl border border-destructive bg-card px-3.5 py-2 text-xs text-foreground outline-none"
            />
            <Button variant="danger" size="sm" type="submit">
              Confirm Permanent Erasure
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
};
