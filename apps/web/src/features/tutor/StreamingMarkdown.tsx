import React, { useMemo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/contrib/mhchem";

import { ErrorBoundary } from "../../components/ErrorBoundary";
import { CalloutCard } from "./markdown/CalloutCards";
import { extractCalloutFromBlockquote, groupPracticeCallouts } from "./markdown/calloutUtils";
import { MarkdownPre } from "./markdown/MarkdownCode";
import { preprocessLatex } from "./markdown/latexPreprocessor";
import { healStreamingMarkdown } from "./markdown/streamingAutoHealer";

interface StreamingMarkdownProps {
  content: string;
  isStreaming?: boolean;
  className?: string;
}

const KATEX_OPTIONS = {
  throwOnError: false,
  strict: false,
  trust: false,
  macros: {
    "\\vec": "\\overrightarrow{#1}",
    "\\unit": "\\mathrm{#1}",
    "\\degree": "^\\circ",
    "\\mol": "\\mathrm{mol}",
    "\\diff": "\\mathrm{d}",
    "\\pdiff": "\\partial",
    "\\N": "\\mathbb{N}",
    "\\Z": "\\mathbb{Z}",
    "\\Q": "\\mathbb{Q}",
    "\\R": "\\mathbb{R}",
    "\\C": "\\mathbb{C}",
  },
};

function remarkDisableIndentedCode(this: { data: () => Record<string, unknown> }) {
  const data = this.data();
  const ext = (data.micromarkExtensions as unknown[] | undefined) || [];
  ext.push({ disable: { null: ["codeIndented"] } });
  data.micromarkExtensions = ext;
}

export const StreamingMarkdown: React.FC<StreamingMarkdownProps> = React.memo(
  ({ content, isStreaming = false, className = "" }) => {
    const processed = useMemo(() => {
      if (!content) return "";
      const healed = isStreaming ? healStreamingMarkdown(content) : content;
      return groupPracticeCallouts(preprocessLatex(healed));
    }, [content, isStreaming]);

    const rehypePlugins = useMemo(
      () => [
        [
          rehypeKatex,
          {
            ...KATEX_OPTIONS,
            errorColor: isStreaming ? "transparent" : "var(--danger)",
          },
        ],
      ],
      [isStreaming],
    );

    const components = useMemo<Components>(
      () => ({
        pre: ({ children }) => <MarkdownPre isStreaming={isStreaming}>{children}</MarkdownPre>,
        table: ({ children }) => (
          <div className="markdown-table-wrap">
            <table>{children}</table>
          </div>
        ),
        blockquote: ({ children }) => {
          const { type, cleanedChildren } = extractCalloutFromBlockquote(children);
          if (type) {
            return <CalloutCard kind={type}>{cleanedChildren}</CalloutCard>;
          }
          return <blockquote>{children}</blockquote>;
        },
        a: ({ href, children }) => (
          <a href={href} target="_blank" rel="noopener noreferrer">
            {children}
          </a>
        ),
      }),
      [isStreaming],
    );

    return (
      <ErrorBoundary inline sectionName="Formatted explanation">
        <div className={`markdown-content ${className}`}>
          <ReactMarkdown
            remarkPlugins={[remarkGfm, remarkMath, remarkDisableIndentedCode as never]}
            rehypePlugins={rehypePlugins as never}
            components={components}
          >
            {processed}
          </ReactMarkdown>
          {isStreaming && (
            <span className="inline-block w-1.5 h-4 ml-0.5 bg-primary animate-pulse align-middle rounded-xs" />
          )}
        </div>
      </ErrorBoundary>
    );
  },
);
