import React, { useCallback, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AlertCircle, CheckCircle2, Info, AlertTriangle, X } from "lucide-react";
import { ToastContext, type ToastItem, type ToastVariant } from "./toast-context-def";
import { cn } from "../components/ui/cn";

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timersRef = useRef<Map<string, number>>(new Map());

  const dismiss = useCallback((id: string) => {
    const timer = timersRef.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback((message: string, variant: ToastVariant = "info") => {
    if (!message) return;
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-3), { id, variant, message }]);
    const timer = window.setTimeout(() => {
      timersRef.current.delete(id);
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
    timersRef.current.set(id, timer);
  }, []);

  const value = useMemo(
    () => ({
      showToast,
      success: (msg: string) => showToast(msg, "success"),
      error: (msg: string) => showToast(msg, "error"),
      warning: (msg: string) => showToast(msg, "warning"),
      info: (msg: string) => showToast(msg, "info"),
    }),
    [showToast],
  );

  const toastPortal =
    typeof document !== "undefined" && toasts.length > 0
      ? createPortal(
          <div
            aria-live="polite"
            className="fixed top-4 right-4 z-9999 flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2 pointer-events-none"
          >
            {toasts.map((t) => (
              <div
                key={t.id}
                role={t.variant === "error" ? "alert" : "status"}
                className={cn(
                  "pointer-events-auto flex items-start gap-2.5 rounded-xl border bg-card px-3.5 py-3 text-xs text-card-foreground shadow-lg ring-1 ring-black/5 transition-all",
                  t.variant === "success" && "border-success/50",
                  t.variant === "error" && "border-danger/50",
                  t.variant === "warning" && "border-warning/50",
                  t.variant === "info" && "border-border",
                )}
              >
                {t.variant === "success" && (
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" />
                )}
                {t.variant === "error" && (
                  <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" />
                )}
                {t.variant === "warning" && (
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
                )}
                {t.variant === "info" && <Info className="mt-0.5 size-4 shrink-0 text-primary" />}
                <span className="flex-1 leading-relaxed font-medium">{t.message}</span>
                <button
                  type="button"
                  onClick={() => dismiss(t.id)}
                  aria-label="Dismiss notification"
                  className="rounded p-0.5 text-foreground-muted hover:text-foreground cursor-pointer"
                >
                  <X className="size-3.5" />
                </button>
              </div>
            ))}
          </div>,
          document.body,
        )
      : null;

  return (
    <ToastContext.Provider value={value}>
      {children}
      {toastPortal}
    </ToastContext.Provider>
  );
};
