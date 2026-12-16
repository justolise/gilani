import React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "./cn";

export interface LoaderProps extends React.HTMLAttributes<HTMLDivElement> {
  size?: "sm" | "md" | "lg";
  text?: string;
}

export const Loader: React.FC<LoaderProps> = ({ className, size = "md", text, ...props }) => {
  const sizeClasses = {
    sm: "size-4",
    md: "size-6",
    lg: "size-8",
  };

  return (
    <div className={cn("flex flex-col items-center justify-center gap-2", className)} {...props}>
      <Loader2 className={cn("animate-spin text-primary", sizeClasses[size])} />
      {text && <span className="text-xs text-muted-foreground font-medium">{text}</span>}
    </div>
  );
};

export type SkeletonProps = React.HTMLAttributes<HTMLDivElement>;

export const Skeleton: React.FC<SkeletonProps> = ({ className, ...props }) => {
  return (
    <div aria-hidden="true" className={cn("skeleton-shimmer rounded-xl", className)} {...props} />
  );
};
