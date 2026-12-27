import React, { useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Eye,
  EyeOff,
  FileText,
  HelpCircle,
  Info,
  Lightbulb,
  ListOrdered,
  Sparkles,
} from "lucide-react";
import { cn } from "../../../components/ui/cn";
import { extractNodeText, type CalloutKind } from "./calloutUtils";

const CALLOUT_META: Record<
  CalloutKind,
  { label: string; borderClass: string; badgeClass: string; icon: React.ReactNode }
> = {
  DEFINITION: {
    label: "Definition",
    borderClass: "border-primary/30 bg-primary/5",
    badgeClass: "text-primary",
    icon: <BookOpen className="size-4 shrink-0" />,
  },
  EXAMPLE: {
    label: "Worked Example",
    borderClass: "border-success/30 bg-success/5",
    badgeClass: "text-success",
    icon: <Sparkles className="size-4 shrink-0" />,
  },
  WARNING: {
    label: "Common Mistake / Watch Out",
    borderClass: "border-warning/40 bg-warning/8",
    badgeClass: "text-warning",
    icon: <AlertTriangle className="size-4 shrink-0" />,
  },
  CAUTION: {
    label: "Caution",
    borderClass: "border-danger/35 bg-danger/5",
    badgeClass: "text-danger",
    icon: <AlertTriangle className="size-4 shrink-0" />,
  },
  TIP: {
    label: "Study Tip",
    borderClass: "border-success/30 bg-success/5",
    badgeClass: "text-success",
    icon: <Lightbulb className="size-4 shrink-0" />,
  },
  HINT: {
    label: "Hint",
    borderClass: "border-primary/25 bg-surface-muted/60",
    badgeClass: "text-primary",
    icon: <Lightbulb className="size-4 shrink-0" />,
  },
  NOTE: {
    label: "Note",
    borderClass: "border-border bg-surface-muted/50",
    badgeClass: "text-primary",
    icon: <Info className="size-4 shrink-0" />,
  },
  IMPORTANT: {
    label: "Key Point",
    borderClass: "border-primary/35 bg-primary/6",
    badgeClass: "text-primary",
    icon: <Info className="size-4 shrink-0" />,
  },
  SUMMARY: {
    label: "Summary",
    borderClass: "border-border bg-surface-muted/60",
    badgeClass: "text-foreground",
    icon: <FileText className="size-4 shrink-0" />,
  },
  STEP: {
    label: "Step",
    borderClass: "border-border bg-surface-muted/40",
    badgeClass: "text-primary",
    icon: <ListOrdered className="size-4 shrink-0" />,
  },
  PRACTICE: {
    label: "Practice Questions",
    borderClass: "border-primary/35 bg-primary/5",
    badgeClass: "text-primary",
    icon: <HelpCircle className="size-4 shrink-0" />,
  },
  PRACTICE_GROUP: {
    label: "Practice Questions",
    borderClass: "border-primary/35 bg-primary/5",
    badgeClass: "text-primary",
    icon: <HelpCircle className="size-4 shrink-0" />,
  },
};

function splitPracticeAnswer(children: React.ReactNode): {
  questionNodes: React.ReactNode[];
  answerNodes: React.ReactNode[];
} {
  const arr = React.Children.toArray(children);
  if (arr.length === 0) return { questionNodes: [], answerNodes: [] };

  const answerPattern = /(?:^|\n|\s+)(?:answer|solution|worked solution|explanation)\s*:/i;
  let splitIdx = -1;
  for (let i = 0; i < arr.length; i++) {
    if (answerPattern.test(extractNodeText(arr[i]))) {
      splitIdx = i;
      break;
    }
  }
  if (splitIdx === -1) return { questionNodes: arr, answerNodes: [] };
  if (splitIdx === 0) {
    const full = extractNodeText(arr[0]);
    const match = full.match(answerPattern);
    if (match && match.index !== undefined && match.index > 0) {
      return {
        questionNodes: [<span key="q">{full.slice(0, match.index).trim()}</span>],
        answerNodes: [<span key="a">{full.slice(match.index).trim()}</span>, ...arr.slice(1)],
      };
    }
    return { questionNodes: arr, answerNodes: [] };
  }
  return { questionNodes: arr.slice(0, splitIdx), answerNodes: arr.slice(splitIdx) };
}

function splitByHr(children: React.ReactNode): React.ReactNode[][] {
  const arr = React.Children.toArray(children);
  const groups: React.ReactNode[][] = [[]];
  for (const child of arr) {
    if (React.isValidElement(child) && child.type === "hr") {
      groups.push([]);
    } else {
      groups[groups.length - 1].push(child);
    }
  }
  return groups.filter((g) => g.length > 0);
}

const PracticeItem: React.FC<{ index: number; nodes: React.ReactNode[] }> = ({ index, nodes }) => {
  const [showAnswer, setShowAnswer] = useState(false);
  const { questionNodes, answerNodes } = splitPracticeAnswer(nodes);
  return (
    <div className="space-y-2">
      <div className="flex items-start gap-2.5 min-w-0">
        <span className="inline-flex size-5 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground text-[11px] font-bold mt-0.5">
          {index}
        </span>
        <div className="flex-1 min-w-0 text-sm text-foreground space-y-1.5">{questionNodes}</div>
      </div>
      {answerNodes.length > 0 && (
        <div className="pl-7.5">
          <button
            type="button"
            onClick={() => setShowAnswer((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors cursor-pointer"
          >
            {showAnswer ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
            <span>{showAnswer ? "Hide Solution" : "Show Solution"}</span>
          </button>
          {showAnswer && (
            <div className="mt-2 rounded-lg border border-success/30 bg-success/5 p-3 text-xs text-foreground space-y-1.5">
              <div className="flex items-center gap-1.5 font-semibold text-success">
                <CheckCircle2 className="size-3.5" />
                <span>Solution</span>
              </div>
              {answerNodes}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export const CalloutCard: React.FC<{
  kind: CalloutKind;
  children: React.ReactNode;
}> = ({ kind, children }) => {
  const meta = CALLOUT_META[kind] || CALLOUT_META.NOTE;

  if (kind === "PRACTICE_GROUP" || kind === "PRACTICE") {
    const items = splitByHr(children);
    return (
      <div
        className={cn(
          "my-3.5 min-w-0 max-w-full overflow-hidden rounded-xl border p-4 space-y-3",
          meta.borderClass,
        )}
      >
        <div
          className={cn(
            "flex items-center gap-2 text-xs font-semibold uppercase tracking-wide border-b border-border/60 pb-2",
            meta.badgeClass,
          )}
        >
          {meta.icon}
          <span>Practice Questions</span>
        </div>
        <div className="max-h-130 space-y-3.5 overflow-y-auto pr-1 wrap-break-word">
          {items.map((nodes, idx) => (
            <PracticeItem key={idx} index={idx + 1} nodes={nodes} />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div
      className={cn(
        "my-3.5 min-w-0 max-w-full overflow-hidden rounded-xl border p-3.5 space-y-1.5",
        meta.borderClass,
      )}
    >
      <div
        className={cn(
          "flex items-center gap-2 text-xs font-semibold uppercase tracking-wide",
          meta.badgeClass,
        )}
      >
        {meta.icon}
        <span>{meta.label}</span>
      </div>
      <div className="max-h-105 overflow-y-auto pr-1 text-sm text-foreground space-y-1.5 min-w-0 wrap-break-word">
        {children}
      </div>
    </div>
  );
};
