import React, { useMemo } from "react";
import { preprocessLatex } from "./markdown/latexPreprocessor";
import { healStreamingMarkdown } from "./markdown/streamingAutoHealer";

interface StreamingMarkdownProps {
  content: string;
  isStreaming?: boolean;
}

export const StreamingMarkdown: React.FC<StreamingMarkdownProps> = ({
  content,
  isStreaming = false,
}) => {
  const processedContent = useMemo(() => {
    if (!content) return "";
    const healed = isStreaming ? healStreamingMarkdown(content) : content;
    return preprocessLatex(healed);
  }, [content, isStreaming]);

  return (
    <div className="prose prose-slate max-w-none dark:prose-invert text-sm leading-relaxed whitespace-pre-wrap font-sans">
      {processedContent}
      {isStreaming && (
        <span className="inline-block w-1.5 h-4 ml-0.5 bg-[var(--primary)] animate-pulse align-middle" />
      )}
    </div>
  );
};
