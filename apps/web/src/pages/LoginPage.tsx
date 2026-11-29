import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import { GraduationCap, Mail, Phone, KeyRound, ArrowRight } from "lucide-react";
import { Button } from "../components/ui/Button";

export const LoginPage: React.FC = () => {
  const { loginWithOtp, verifyOtp } = useAuth();
  const navigate = useNavigate();

  const [channel, setChannel] = useState<"email" | "phone">("email");
  const [destination, setDestination] = useState("");
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<"request" | "verify">("request");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await loginWithOtp(destination, channel);
      setStep("verify");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to send verification code");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await verifyOtp(destination, otp, channel);
      navigate("/tutor");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Invalid or expired code");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 p-4 font-sans text-slate-100">
      <div className="w-full max-w-md rounded-3xl border border-slate-800 bg-slate-900/90 p-8 shadow-2xl backdrop-blur-xl">
        <div className="text-center mb-8">
          <div className="mx-auto mb-3 flex size-14 items-center justify-center rounded-2xl bg-sky-500/10 text-sky-400">
            <GraduationCap className="size-8" />
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white">GilaniAI</h2>
          <p className="mt-1 text-sm text-slate-400">
            Kenya's AI Tutor for CBC & KCSE Secondary Excellence
          </p>
        </div>

        {error && (
          <div className="mb-6 rounded-xl border border-rose-900/50 bg-rose-950/60 p-3.5 text-xs text-rose-300">
            {error}
          </div>
        )}

        {step === "request" ? (
          <form onSubmit={handleRequestOtp} className="space-y-4">
            <div className="grid grid-cols-2 gap-2 p-1 bg-slate-950/60 rounded-xl border border-slate-800">
              <button
                type="button"
                onClick={() => setChannel("email")}
                className={`py-2 text-xs font-semibold rounded-lg transition-colors cursor-pointer ${
                  channel === "email"
                    ? "bg-sky-500 text-slate-950 shadow-xs"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Email
              </button>
              <button
                type="button"
                onClick={() => setChannel("phone")}
                className={`py-2 text-xs font-semibold rounded-lg transition-colors cursor-pointer ${
                  channel === "phone"
                    ? "bg-sky-500 text-slate-950 shadow-xs"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                SMS (M-Pesa)
              </button>
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-slate-300">
                {channel === "email"
                  ? "Student or Parent Email"
                  : "Kenyan Phone Number (07XX / 01XX)"}
              </label>
              <div className="relative">
                {channel === "email" ? (
                  <Mail className="absolute left-3.5 top-3.5 size-4.5 text-slate-500" />
                ) : (
                  <Phone className="absolute left-3.5 top-3.5 size-4.5 text-slate-500" />
                )}
                <input
                  type={channel === "email" ? "email" : "tel"}
                  required
                  placeholder={channel === "email" ? "student@example.com" : "0712345678"}
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950/80 px-3.5 py-2.5 pl-11 text-sm text-white placeholder-slate-500 outline-none transition-all focus:border-sky-500 focus:ring-2 focus:ring-sky-500/20"
                />
              </div>
            </div>

            <Button type="submit" disabled={loading} className="w-full mt-2">
              <span>{loading ? "Sending Code..." : "Continue with Passwordless Code"}</span>
              <ArrowRight className="size-4" />
            </Button>
          </form>
        ) : (
          <form onSubmit={handleVerifyOtp} className="space-y-4">
            <div className="space-y-1.5 text-center">
              <label className="text-xs font-medium text-slate-300">
                Enter the 6-Digit Code sent to <span className="text-sky-400">{destination}</span>
              </label>
              <div className="relative pt-2">
                <input
                  type="text"
                  required
                  maxLength={6}
                  placeholder="••••••"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950/80 px-4 py-3 text-center text-2xl font-mono tracking-[0.5em] text-white placeholder-slate-600 outline-none transition-all focus:border-sky-500 focus:ring-2 focus:ring-sky-500/20"
                />
              </div>
            </div>

            <Button type="submit" disabled={loading} className="w-full">
              <KeyRound className="size-4" />
              <span>{loading ? "Verifying..." : "Verify & Sign In"}</span>
            </Button>

            <button
              type="button"
              onClick={() => setStep("request")}
              className="w-full text-center text-xs text-slate-400 hover:text-slate-200 transition-colors pt-1 cursor-pointer"
            >
              ← Change {channel} destination
            </button>
          </form>
        )}
      </div>
    </div>
  );
};
