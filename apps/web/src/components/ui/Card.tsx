import React from "react";
import { cn } from "./cn";

export const Card: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({ className, ...props }) => {
  return (
    <div
      className={cn(
        "rounded-2xl border border-border bg-card text-card-foreground p-5 shadow-xs transition-shadow hover:shadow-sm",
        className,
      )}
      {...props}
    />
  );
};

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: "success" | "warning" | "info" | "neutral" | "danger";
}

export const Badge: React.FC<BadgeProps> = ({ className, variant = "neutral", ...props }) => {
  const variants = {
    success:
      "bg-emerald-50 text-emerald-800 border-emerald-200/60 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-800/60",
    warning:
      "bg-amber-50 text-amber-800 border-amber-200/60 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-800/60",
    info: "bg-[var(--accent)] text-[var(--accent-foreground)] border-[var(--border)]",
    neutral: "bg-[var(--secondary)] text-[var(--secondary-foreground)] border-[var(--border)]",
    danger:
      "bg-rose-50 text-rose-800 border-rose-200/60 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800/60",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border",
        variants[variant],
        className,
      )}
      {...props}
    />
  );
};
