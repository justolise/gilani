import React from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";
import { Button, Card } from "./ui";

interface ErrorBoundaryProps {
  children: React.ReactNode;
  inline?: boolean;
  sectionName?: string;
  fallbackContent?: React.ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  override componentDidCatch(error: Error, info: React.ErrorInfo): void {
    console.error("[ErrorBoundary]", this.props.sectionName || "app", error, info.componentStack);
  }

  override render(): React.ReactNode {
    if (this.state.hasError) {
      if (this.props.inline) {
        return (
          <Card className="space-y-3 border-danger/30 bg-danger/5">
            <div className="flex items-center gap-2 text-xs font-semibold text-danger">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>
                {this.props.sectionName
                  ? `${this.props.sectionName} could not be displayed.`
                  : "This section could not be displayed."}
              </span>
            </div>
            <p className="text-xs text-foreground-muted">
              Other parts of the workspace are unaffected. The original content is preserved below.
            </p>
            {this.props.fallbackContent && (
              <div className="max-h-80 overflow-auto rounded-lg border border-border bg-surface p-3">
                {this.props.fallbackContent}
              </div>
            )}
            <div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => this.setState({ hasError: false })}
                className="gap-1.5"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Retry</span>
              </Button>
            </div>
          </Card>
        );
      }

      return (
        <div className="flex min-h-screen items-center justify-center bg-background p-6">
          <Card className="max-w-md w-full space-y-4 text-center">
            <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-danger/10 text-danger">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <div className="space-y-1">
              <h1 className="text-lg font-bold font-serif text-foreground">Something went wrong</h1>
              <p className="text-xs text-foreground-muted">
                Please try again or reload the page to continue.
              </p>
            </div>
            <div className="flex justify-center gap-2 pt-1">
              <Button
                variant="outline"
                size="sm"
                onClick={() => this.setState({ hasError: false })}
              >
                Try Again
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => window.location.reload()}
                className="gap-1.5"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>Reload App</span>
              </Button>
            </div>
          </Card>
        </div>
      );
    }

    return this.props.children;
  }
}
