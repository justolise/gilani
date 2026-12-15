import React, { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { cn } from "./cn";

export interface DrawerProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
  description?: string;
  children: React.ReactNode;
  position?: "left" | "right" | "bottom";
  className?: string;
}

export const Drawer: React.FC<DrawerProps> = ({
  isOpen,
  onClose,
  title,
  description,
  children,
  position = "right",
  className,
}) => {
  const dialogRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!isOpen) return;

    const previousOverflow = document.body.style.overflow;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const focusableSelector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

    const focusFirst = () => {
      const first = dialogRef.current?.querySelector<HTMLElement>(focusableSelector);
      (first ?? dialogRef.current)?.focus();
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }

      if (event.key !== "Tab" || !dialogRef.current) return;
      const focusable = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(focusableSelector));
      if (!focusable.length) {
        event.preventDefault();
        dialogRef.current.focus();
        return;
      }

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", handleKeyDown);
    const frame = window.requestAnimationFrame(focusFirst);

    return () => {
      window.cancelAnimationFrame(frame);
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
      previousFocus?.focus();
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const positionStyles = {
    left: "top-0 left-0 bottom-0 w-80 max-w-[85vw] border-r border-border animate-in slide-in-from-left duration-200",
    right: "top-0 right-0 bottom-0 w-80 max-w-[85vw] border-l border-border animate-in slide-in-from-right duration-200",
    bottom: "bottom-0 left-0 right-0 max-h-[85vh] rounded-t-2xl border-t border-border animate-in slide-in-from-bottom duration-200",
  }[position];

  return (
    <div className="fixed inset-0 z-50 flex" role="presentation">
      <button type="button" className="fixed inset-0 cursor-default bg-black/40 backdrop-blur-xs transition-opacity" onClick={onClose} aria-label="Close menu" tabIndex={-1} />
      <div
        ref={dialogRef}
        className={cn("relative z-10 flex flex-col bg-surface shadow-2xl focus:outline-none", positionStyles, className)}
        role="dialog"
        aria-modal="true"
        aria-label={title || "Navigation menu"}
        tabIndex={-1}
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            {title && <h2 className="text-sm font-semibold text-foreground">{title}</h2>}
            {description && <p className="mt-0.5 text-xs text-foreground-muted">{description}</p>}
          </div>
          <button type="button" onClick={onClose} className="rounded-lg p-1 text-foreground-muted transition-colors hover:bg-surface-muted hover:text-foreground" aria-label="Close drawer">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
};
