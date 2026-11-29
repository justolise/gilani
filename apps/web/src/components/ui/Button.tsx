import React from "react";
import { cn } from "./cn";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "danger" | "ghost";
  size?: "sm" | "md" | "lg" | "icon";
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", disabled, ...props }, ref) => {
    const variants = {
      primary:
        "bg-[var(--primary)] hover:opacity-90 text-[var(--primary-foreground)] shadow-xs font-semibold active:scale-[0.98]",
      secondary:
        "bg-[var(--secondary)] hover:bg-[var(--accent)] text-[var(--secondary-foreground)] font-semibold active:scale-[0.98]",
      outline:
        "border border-[var(--border)] hover:bg-[var(--muted)] text-[var(--foreground)] active:scale-[0.98]",
      danger:
        "bg-[var(--destructive)] hover:opacity-90 text-[var(--destructive-foreground)] font-semibold active:scale-[0.98]",
      ghost:
        "hover:bg-[var(--muted)] text-[var(--muted-foreground)] hover:text-[var(--foreground)]",
    };

    const sizes = {
      sm: "h-8 px-3 text-xs rounded-lg gap-1.5",
      md: "h-10 px-4 text-sm rounded-xl gap-2",
      lg: "h-11 px-6 text-base rounded-xl gap-2.5",
      icon: "h-9 w-9 rounded-lg flex items-center justify-center p-0",
    };

    return (
      <button
        ref={ref}
        disabled={disabled}
        className={cn(
          "inline-flex items-center justify-center cursor-pointer transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ring)] disabled:pointer-events-none disabled:opacity-50",
          variants[variant],
          sizes[size],
          className,
        )}
        {...props}
      />
    );
  },
);

Button.displayName = "Button";
